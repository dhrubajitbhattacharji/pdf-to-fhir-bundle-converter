from datetime import datetime, timezone
from typing import Optional
from .utils import safe_id, clean_date, clean_string


def build_patient(data: dict) -> dict:
    patient = data.get("patient", {})
    name_text = clean_string(patient.get("name")) or "Unknown"
    parts = name_text.split()
    given = parts[:-1] if len(parts) > 1 else parts
    family = parts[-1] if len(parts) > 1 else ""

    gender = (patient.get("gender") or "unknown").lower()
    if gender not in {"male", "female", "other", "unknown"}:
        gender = "unknown"
    birth_date = clean_date(patient.get("dob"))

    patient_resource = {
        "resourceType": "Patient",
        "id": safe_id(patient.get("id")),
        "name": [
            {
                "text": name_text,
                "given": given,
            }
        ],
        "gender": gender,
    }
    if family:
        patient_resource["name"][0]["family"] = family
    if birth_date:
        patient_resource["birthDate"] = birth_date
    return patient_resource


def build_organization(data: dict) -> Optional[dict]:
    org = data.get("facility", {})
    if not org:
        return None
    return {
        "resourceType": "Organization",
        "id": safe_id(org.get("id")),
        "name": org.get("name") or "Unknown Facility",
    }


def build_practitioner(data: dict) -> Optional[dict]:
    prac = data.get("practitioner", {})
    if not prac:
        return None
    return {
        "resourceType": "Practitioner",
        "id": safe_id(prac.get("id")),
        "name": [{"text": prac.get("name") or "Unknown"}],
    }


def build_document_reference(pdf_name: str, patient_ref: str) -> dict:
    doc_id = safe_id(pdf_name)
    return {
        "resourceType": "DocumentReference",
        "id": doc_id,
        "status": "current",
        "subject": {"reference": patient_ref},
        "content": [
            {
                "attachment": {
                    "contentType": "application/pdf",
                    "title": pdf_name,
                    "url": f"urn:uuid:{doc_id}",
                }
            }
        ],
    }


def build_observation(obs: dict, patient_id: str) -> dict:
    obs_id = safe_id(obs.get("id"))
    obs_res = {
        "resourceType": "Observation",
        "id": obs_id,
        "status": "final",
        "code": {"text": obs.get("name") or "Observation"},
        "subject": {"reference": f"Patient/{patient_id}"},
    }
    
    value = obs.get("value")
    unit = obs.get("unit")
    if value is not None:
        if isinstance(value, str):
            value = value.strip()
        if isinstance(value, (int, float)) and unit:
            obs_res["valueQuantity"] = {
                "value": value,
                "unit": unit,
            }
        elif value:
            obs_res["valueString"] = str(value)
    
    ref_range = obs.get("referenceRange")
    if ref_range:
        obs_res["referenceRange"] = [{"text": str(ref_range)}]
    
    return obs_res

# based on the diagnostic_report from fhir r4 docs
def build_diagnostic_report_bundle(data: dict, pdf_name: str) -> dict:
    reports = data.get("reports")
    if not reports:
        reports = [data]

    entry = []
    for report_item in reports:
        patient = build_patient(report_item)
        practitioner = build_practitioner(report_item)
        organization = build_organization(report_item)

        observations = []
        obs_refs = []
        for obs in report_item.get("observations", []):
            obs_res = build_observation(obs, patient['id'])
            observations.append(obs_res)
            obs_refs.append({"reference": f"Observation/{obs_res['id']}"})

        report = report_item.get("report", {})
        report_id = safe_id(report.get("id"))
        diagnostic_report = {
            "resourceType": "DiagnosticReport",
            "id": report_id,
            "status": "final",
            "code": {"text": report.get("code") or "Diagnostic Report"},
            "subject": {"reference": f"Patient/{patient['id']}"},
            "result": obs_refs,
        }
        
        conclusion = clean_string(report.get("conclusion"))
        if conclusion:
            diagnostic_report["conclusion"] = conclusion
        issued = clean_date(report.get("issued"))
        effective = clean_date(report.get("effectiveDateTime"))
        if issued:
            diagnostic_report["issued"] = issued
        if effective:
            diagnostic_report["effectiveDateTime"] = effective

        doc_ref = build_document_reference(pdf_name, f"Patient/{patient['id']}")

        entry.append({"resource": patient})
        entry.append({"resource": diagnostic_report})
        entry.append({"resource": doc_ref})
        for obs in observations:
            entry.append({"resource": obs})
        if practitioner:
            entry.append({"resource": practitioner})
        if organization:
            entry.append({"resource": organization})

    return {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": entry,
    }

# based on the discharge summary from fhir r4 docs
def build_discharge_summary_bundle(data: dict, pdf_name: str) -> dict:
    patient = build_patient(data)
    practitioner = build_practitioner(data)
    organization = build_organization(data)

    summary = data.get("summary", {})
    composition_id = safe_id(summary.get("id"))

    # Resolve date: use clean_date to normalize, fall back to current UTC
    raw_date = summary.get("date")
    composition_date = clean_date(raw_date) or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Build author reference (required by FHIR R4 Composition)
    author_ref = []
    if practitioner:
        author_ref.append({"reference": f"Practitioner/{practitioner['id']}"})
    else:
        author_ref.append({"display": "Unknown"})

    composition = {
        "resourceType": "Composition",
        "id": composition_id,
        "status": "final",
        "type": {"text": "Discharge Summary"},
        "subject": {"reference": f"Patient/{patient['id']}"},
        "date": composition_date,
        "author": author_ref,
        "title": summary.get("title") or "Discharge Summary",
        "section": [],
    }

    for section in summary.get("sections", []):
        title = section.get("title") or ""
        text = section.get("text") or ""
        # Skip empty or placeholder sections
        if not title or (title.lower() == "section" and not text.strip()):
            continue
        composition["section"].append({
            "title": title,
            "text": {"status": "generated", "div": text},
        })

    doc_ref = build_document_reference(pdf_name, f"Patient/{patient['id']}")

    entry = [{"resource": patient}, {"resource": composition}, {"resource": doc_ref}]
    if practitioner:
        entry.append({"resource": practitioner})
    if organization:
        entry.append({"resource": organization})

    return {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": entry,
    }

# routing by class
def build_bundle(doc_type: str, data: dict, pdf_name: str) -> dict:
    if doc_type == "diagnostic_report":
        return build_diagnostic_report_bundle(data, pdf_name)
    if doc_type == "discharge_summary":
        return build_discharge_summary_bundle(data, pdf_name)
    
    # more could be added
    raise ValueError(f"Unsupported type: {doc_type}")
