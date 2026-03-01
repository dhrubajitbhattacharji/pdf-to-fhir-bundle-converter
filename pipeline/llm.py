import json
import os
import re
from datetime import datetime, timezone
from typing import Optional
import requests
from .utils import chunk_text


def openai_chat(
    endpoint: str,
    api_key: str,
    model: str,
    messages: list,
    temperature: float = 0,
    max_tokens: int = 1024,
    response_format: Optional[dict] = None,
) -> str:

    url = endpoint.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if response_format:
        payload["response_format"] = response_format
    resp = requests.post(url, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def write_debug_response(config: dict, kind: str, text: str) -> str:
    debug_dir = config.get("debug_dir", "output/llm_raw")
    os.makedirs(debug_dir, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_kind = re.sub(r"[^A-Za-z0-9\-_.]", "-", kind)
    path = os.path.join(debug_dir, f"{stamp}-{safe_kind}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text or "")
    return path


def parse_json_response(text: str) -> dict:
    if text is None:
        raise ValueError("Empty response")

    raw = text.strip()

    try:
        return json.loads(raw)
    except Exception:
        pass
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw)
    if fence_match:
        fenced = fence_match.group(1).strip()
        try:
            return json.loads(fenced)
        except Exception:
            pass

    obj_match = re.search(r"\{[\s\S]*\}", raw)
    if obj_match:
        return json.loads(obj_match.group(0))
    
    arr_match = re.search(r"\[[\s\S]*\]", raw)
    if arr_match:
        return json.loads(arr_match.group(0))

    raise ValueError("No JSON object found in response")


def repair_json_response(config: dict, cfg: dict, prompt: str, raw_text: str, kind: str) -> dict:
    repair_system = "You are a strict JSON formatter. Output JSON only."
    repair_prompt = (
        "Return JSON only. Use this schema description:\n"
        f"{prompt}\n\n"
        "Convert the following content into valid JSON that matches the schema."
    )
    messages = [
        {"role": "system", "content": repair_system},
        {"role": "user", "content": repair_prompt + "\n\n" + (raw_text or "")[:12000]},
    ]
    response_format = {"type": "json_object"} if cfg.get("json_mode") else None
    response = openai_chat(
        cfg["endpoint"],
        cfg["api_key"],
        cfg["model"],
        messages,
        temperature=0,
        max_tokens=2000,
        response_format=response_format,
    )
    try:
        return parse_json_response(response)
    except ValueError as exc:
        path = write_debug_response(config, f"repair-{kind}", response)
        raise ValueError(f"Repair JSON failed. Raw saved to {path}") from exc


def classify_document(config: dict, image_b64: Optional[str], text: str) -> dict:
    cfg = config["classification"]
    content = [{"type": "text", "text": cfg["prompt"]}]
    if image_b64:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/png;base64,{image_b64}"},
        })
    if text:
        # no need to choke the llm so keeping it short
        content.append({"type": "text", "text": "\n\nExtracted text:\n" + text[:6000]})

    messages = [
        {"role": "system", "content": cfg["system"]},
        {"role": "user", "content": content},
    ]

    response_format = {"type": "json_object"} if cfg.get("json_mode") else None
    response = openai_chat(
        cfg["endpoint"],
        cfg["api_key"],
        cfg["model"],
        messages,
        temperature=0,
        max_tokens=400,
        response_format=response_format,
    )
    try:
        return parse_json_response(response)
    except ValueError:
        write_debug_response(config, "classification", response)
        return repair_json_response(config, cfg, cfg["prompt"], response, "classification")

# hallucination utils
def normalize_doc_type(value: str, text: str) -> Optional[str]:
    if not value:
        value = ""
    value = value.strip().lower()
    mapping = {
        "diagnostic_report": "diagnostic_report",
        "diagnostic report": "diagnostic_report",
        "lab report": "diagnostic_report",
        "discharge_summary": "discharge_summary",
        "discharge summary": "discharge_summary",
    }
    if value in mapping:
        return mapping[value]

    text = (text or "").lower()
    if "discharge" in text:
        return "discharge_summary"
    if "diagnostic" in text or "lab" in text or "laboratory" in text:
        return "diagnostic_report"
    return None


def extract_structured(config: dict, doc_type: str, image_b64: Optional[str], text: str) -> dict:
    cfg = config["extraction"]
    prompt = cfg["prompts"].get(doc_type)
    if not prompt:
        raise ValueError(f"No extraction prompt for doc_type: {doc_type}")

    content = [{"type": "text", "text": prompt}]
    if image_b64:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/png;base64,{image_b64}"},
        })
    if text:
        content.append({"type": "text", "text": "\n\nExtracted text:\n" + text[:12000]})

    messages = [
        {"role": "system", "content": cfg["system"]},
        {"role": "user", "content": content},
    ]

    response_format = {"type": "json_object"} if cfg.get("json_mode") else None
    response = openai_chat(
        cfg["endpoint"],
        cfg["api_key"],
        cfg["model"],
        messages,
        temperature=0,
        max_tokens=2000,
        response_format=response_format,
    )
    try:
        return parse_json_response(response)
    except ValueError:
        write_debug_response(config, f"extraction-{doc_type}", response)
        try:
            return repair_json_response(config, cfg, prompt, response, f"extraction-{doc_type}")
        except ValueError:
            if text and text.strip():
                chunk_chars = cfg.get("chunk_chars", 6000)
                overlap = cfg.get("chunk_overlap", 500)
                return extract_structured_chunked(config, cfg, doc_type, prompt, text, chunk_chars, overlap)
            else:
                if doc_type == "diagnostic_report":
                    return {"reports": []}
                else:
                    return {"patient": {}, "summary": {"sections": []}}


def extract_structured_chunked(
    config: dict,
    cfg: dict,
    doc_type: str,
    prompt: str,
    text: str,
    chunk_chars: int,
    overlap: int
) -> dict:
    reports = []
    chunks = chunk_text(text, chunk_chars=chunk_chars, overlap=overlap)
    if not chunks:
        raise ValueError("No text available for chunked extraction")

    for idx, chunk in enumerate(chunks, start=1):
        content = [{"type": "text", "text": prompt}]
        content.append({"type": "text", "text": "\n\nExtracted text chunk:\n" + chunk})
        messages = [
            {"role": "system", "content": cfg["system"]},
            {"role": "user", "content": content},
        ]
        response_format = {"type": "json_object"} if cfg.get("json_mode") else None
        response = openai_chat(
            cfg["endpoint"],
            cfg["api_key"],
            cfg["model"],
            messages,
            temperature=0,
            max_tokens=2000,
            response_format=response_format,
        )
        try:
            data = parse_json_response(response)
        except ValueError:
            write_debug_response(config, f"extraction-{doc_type}-chunk-{idx}", response)
            data = repair_json_response(
                config,
                cfg,
                prompt,
                response,
                f"extraction-{doc_type}-chunk-{idx}",
            )
        chunk_reports = data.get("reports") if isinstance(data, dict) else None
        if not chunk_reports:
            chunk_reports = [data]
        for rep in chunk_reports:
            if isinstance(rep, dict):
                reports.append(rep)

    return {"reports": dedupe_reports(reports)}

# can be used if same report appearing multiple times
def dedupe_reports(reports: list) -> list:
    seen = set()
    result = []
    for rep in reports:
        patient_name = (rep.get("patient", {}) or {}).get("name") or ""
        report_code = (rep.get("report", {}) or {}).get("code") or ""
        obs0 = ""
        observations = rep.get("observations") or []
        if observations:
            obs0 = observations[0].get("name") or ""
        key = (patient_name.strip().lower(), report_code.strip().lower(), obs0.strip().lower())
        if key in seen:
            continue
        seen.add(key)
        result.append(rep)
    return result
