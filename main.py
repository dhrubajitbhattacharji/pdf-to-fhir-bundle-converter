import argparse
import json
import os
import sys
import traceback

from pipeline import (
    load_config,
    load_env,
    extract_text_per_page,
    pdf_to_single_image_b64,
    classify_document,
    extract_structured,
    normalize_doc_type,
    build_bundle,
    validate_bundle,
)
from pipeline.parser import merge_discharge_summaries


def process_pdf(pdf_path: str, config: dict) -> tuple:

    pdf_name = os.path.basename(pdf_path)
    pages_text = extract_text_per_page(pdf_path)
    full_text = "\n\n".join(pages_text)

    # Classify once using first page image + text
    first_page_image = pdf_to_single_image_b64(pdf_path, 0)
    classification = classify_document(config, first_page_image, full_text[:6000])

    doc_type = normalize_doc_type(classification.get("doc_type"), full_text)
    if not doc_type:
        raise ValueError(f"No doc_type in classification for {pdf_name}")

    print(f"  [{pdf_name}] type={doc_type}, pages={len(pages_text)}")

    all_reports = []

    for page_idx, page_text in enumerate(pages_text):
        page_image = pdf_to_single_image_b64(pdf_path, page_idx)

        # Skip pages with no text AND no extractable image
        if not page_text.strip() and not page_image:
            print(f"  page {page_idx+1}: empty, skipping")
            continue

        # Always use LLM — send image + text (whichever is available)
        page_extracted = extract_structured(config, doc_type, page_image, page_text)

        # Normalize to list of reports
        page_reports = page_extracted.get("reports") if isinstance(page_extracted, dict) else None
        if not page_reports:
            page_reports = [page_extracted] if isinstance(page_extracted, dict) else []
        all_reports.extend(page_reports)

    if doc_type == "diagnostic_report":
        extracted = {"reports": all_reports}
    else:
        extracted = merge_discharge_summaries(all_reports) if all_reports else {}

    return doc_type, extracted


def main():
    parser = argparse.ArgumentParser(
        description="Clinical PDF to FHIR bundle pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
                Examples:
                    python main.py --input ./pdfs --output ./output
                    python main.py --input ./pdfs --config custom_config.yaml
                """
    )
    parser.add_argument("--input", required=True, help="Folder with PDF files")
    parser.add_argument("--output", default="output", help="Output folder (default: output)")
    parser.add_argument("--config", default="config.yaml", help="Config file (default: config.yaml)")
    args = parser.parse_args()

    load_env(".env")
    config = load_config(args.config)

    os.makedirs(args.output, exist_ok=True)
    pdf_files = [
        f for f in os.listdir(args.input)
        if f.lower().endswith(".pdf")
    ]

    if not pdf_files:
        print("No PDF files found", file=sys.stderr)
        sys.exit(1)
    print(f"Found {len(pdf_files)} PDF files to process\n")

    # main loop
    for pdf in pdf_files:
        pdf_path = os.path.join(args.input, pdf)
        try:
            doc_type, extracted = process_pdf(pdf_path, config)

            bundle = build_bundle(doc_type, extracted, pdf)

            # Validation
            fhir_schema_path = config.get("fhir_schema_path", "./fhir.schema.json")
            # extra_schemas = config.get("nhcx_schema_paths", [])
            bundle_for_validation = dict(bundle)
            bundle_for_validation.pop("$schema", None)
            errors = validate_bundle(bundle_for_validation, fhir_schema_path)

            out_name = os.path.splitext(pdf)[0] + f".{doc_type}.bundle.json"
            out_path = os.path.join(args.output, out_name)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(bundle, f, indent=2)

            validation_path = out_path.replace(".json", ".validation.json")
            with open(validation_path, "w", encoding="utf-8") as f:
                json.dump({"errors": errors}, f, indent=2)

            if errors:
                print(f"Validation errors: {len(errors)}")
            else:
                print("Validated :)")
            print()
            
        except Exception as e:
            print(f"Error processing {pdf}: {e}", file=sys.stderr)
            traceback.print_exc()
            print()
            continue

    print("Processing completed.")


if __name__ == "__main__":
    main()
