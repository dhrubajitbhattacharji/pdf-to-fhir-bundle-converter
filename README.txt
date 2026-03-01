================================================================================
  Clinical PDF to FHIR Bundle Converter
  ABDM Hackathon - Problem Statement 02 
  URL: https://abdm.gov.in/hackathon-nhcx/fhir-utility?title=Problem%20Statement%2002&problemCategory=Hackathon
================================================================================

TABLE OF CONTENTS
-----------------
  1. Brief Functional Scope
  2. High-Level Architecture
  3. Tools and Libraries Used
  4. Setup Instructions
  5. Dependencies
  6. Implementation Details


================================================================================
1. BRIEF FUNCTIONAL SCOPE
================================================================================

This solution automates the conversion of clinical PDF documents into HL7 FHIR
R4-compliant JSON Bundles, conforming to ABDM (Ayushman Bharat Digital Mission)
standards.

The system accepts two categories of medical documents as input:

  - Diagnostic Reports (laboratory and pathology reports)
  - Discharge Summaries

For each input PDF, the pipeline performs the following operations:

  1. Extracts text and renders page images from the PDF.
  2. Classifies the document type using a Vision Language Model (VLM).
  3. Extracts structured clinical data (patient demographics, observations,
     facility information, practitioner details, report metadata) from each
     page using a VLM with both image and text inputs.
  4. Constructs a FHIR R4 Bundle containing the appropriate resource types
     (Patient, DiagnosticReport, Observation, Composition, Practitioner,
     Organization, DocumentReference).
  5. Validates the generated Bundle against the official FHIR R4 JSON Schema.
  6. Writes the Bundle and a validation report to disk.

The solution handles multi-page documents, merges discharge summary sections
across pages, deduplicates diagnostic report entries, and includes a JSON
repair mechanism for malformed LLM responses.


================================================================================
2. HIGH-LEVEL ARCHITECTURE
================================================================================

The system follows a linear pipeline architecture. Each stage transforms or
enriches the data before passing it to the next.

  +-------+     +-----------+     +----------------+     +------------+
  |  PDF  | --> | Text/Image| --> | Classification | --> | Structured |
  | Input |     | Extraction|     |   (VLM Call)   |     | Extraction |
  +-------+     +-----------+     +----------------+     | (VLM Call) |
                                                         +-----+------+
                                                               |
                                                               v
                                  +------------+     +---------+--------+
                                  | Validation | <-- | FHIR Bundle      |
                                  | (JSON      |     | Construction     |
                                  |  Schema)   |     | (R4 Resources)   |
                                  +-----+------+     +------------------+
                                        |
                                        v
                                  +------------+
                                  |   Output   |
                                  | .bundle.json
                                  | .validation.json
                                  +------------+

Component Breakdown:

  main.py
      Entry point. Orchestrates the pipeline: iterates over PDFs in the
      input directory, invokes classification and extraction, builds FHIR
      Bundles, validates them, and writes output files.

  pipeline/config.py
      Loads YAML configuration with environment variable interpolation.
      Parses .env files for API credentials.

  pipeline/pdf.py
      Handles PDF processing. Extracts text per page using pypdf and renders
      page images to base64-encoded PNGs using PyMuPDF for VLM consumption.

  pipeline/llm.py
      Manages all LLM interactions. Contains functions for document
      classification, structured data extraction, JSON response parsing,
      JSON repair via secondary LLM calls, chunked extraction for long
      documents, and report deduplication.

  pipeline/parser.py
      Merges discharge summary sections extracted from multiple pages into
      a single coherent document, deduplicating section titles and
      concatenating overlapping content.

  pipeline/fhir.py
      Constructs FHIR R4-compliant Bundle resources. Builds Patient,
      Organization, Practitioner, Observation, DiagnosticReport,
      Composition, and DocumentReference resources from extracted data.

  pipeline/validation.py
      Validates generated Bundles against the FHIR R4 JSON Schema using
      JSON Schema Draft 6 validation. Reports structural errors with
      JSON paths.

  pipeline/utils.py
      Utility functions for ID sanitization, date normalization, string
      cleaning, and text chunking.

  config.yaml
      Configuration file defining LLM endpoints, model identifiers,
      system prompts, extraction prompts, and schema paths. API
      credentials are referenced via environment variables.

  fhir.schema.json
      The official HL7 FHIR R4 JSON Schema used for output validation.


================================================================================
3. TOOLS AND LIBRARIES USED
================================================================================

OPEN SOURCE
-----------

  Library/Tool       Version    Purpose
  ----------------   --------   -----------------------------------------------
  Python             3.13.5     Runtime language
  pypdf              6.7.4      Text extraction from PDF documents
  PyMuPDF (fitz)     1.27.1     PDF page rendering to PNG images
  Pillow             12.1.1     Image processing support
  PyYAML             6.0.3      YAML configuration file parsing
  jsonschema         4.26.0     FHIR R4 JSON Schema validation (Draft 6)
  requests           2.32.5     HTTP client for LLM API communication
  vLLM               -          High-throughput LLM inference server (model serving)

  All libraries listed above are open source and available via PyPI or
  GitHub.

  Vision Language Models (Self-Hosted, Open Source / Open Weights)
  ----------------------------------------------------------------

  Model                              Role             Parameters   License
  ---------------------------------  ---------------  ----------   ----------
  google/medgemma-1.5-4b-it          Extraction       4B           Open
  Qwen/Qwen2.5-VL-7B-Instruct       Classification   7B           Apache 2.0

  Both models are open-weight Vision Language Models deployed locally
  using vLLM (https://github.com/vllm-project/vllm), an open-source
  high-throughput inference engine. No external or commercial APIs are
  used at any stage of the pipeline.

  - google/medgemma-1.5-4b-it is a medical-domain VLM from Google,
    used for structured data extraction from clinical documents. It
    processes both page images and extracted text to produce JSON
    output containing patient demographics, observations, and report
    metadata.

  - Qwen/Qwen2.5-VL-7B-Instruct is a general-purpose VLM from the
    Qwen team, used for document classification. It receives the
    first page image and a text excerpt to determine whether the
    input is a diagnostic report or discharge summary.

  vLLM serves both models behind OpenAI-compatible /v1/chat/completions
  endpoints, allowing the pipeline code to interact with them using
  standard HTTP requests without any vendor-specific SDK.

CLOSED SOURCE
-------------

  None. The entire solution -- including model inference -- runs on
  open-source software and open-weight models. No proprietary or
  commercial services are required.


================================================================================
4. SETUP INSTRUCTIONS
================================================================================

PREREQUISITES

  - Python 3.13.5 (tested; 3.10+ should work)
  - vLLM serving the two open-weight models listed in Section 3
  - PDF input files (Diagnostic Reports and/or Discharge Summaries)

STEP 1: Clone or Extract the Project

  Place the project directory on your local machine.

STEP 2: Create a Virtual Environment

  cd PS02-ABDM-HACKATHON
  python -m venv .venv
  source .venv/bin/activate        # macOS / Linux
  .venv\Scripts\activate           # Windows

STEP 3: Install Dependencies

  pip install -r requirements.txt

STEP 4: Configure VScode Schema Validation (only if you're using VSCode)

  edit .vscode/settings.json to add the following: 
  {
    "json.schemas": [
        {
            "fileMatch": [
                "*.bundle.json",
                "*.fhir.json"
            ],
            "url": "./fhir.schema.json"
        }
    ]
  }
  this will ensure the output will match the fhir.schema.json validation 

STEP 5: Configure Environment Variables

  Create a file named .env in the project root with the following contents:

  VLM_1_API_ENDPOINT=http://<vllm-host>:<port>/v1
  VLM_1_API_KEY=<your_vllm_api_key>
  VLM_1_MODEL=google/medgemma-1.5-4b-it
  VLM_2_API_ENDPOINT=http://<vllm-host>:<port>/v1
  VLM_2_API_KEY=<your_vllm_api_key>
  VLM_2_MODEL=Qwen/Qwen2.5-VL-7B-Instruct

  Notes:
  - VLM_1 (google/medgemma-1.5-4b-it) is used for structured data
    extraction from clinical documents.
  - VLM_2 (Qwen/Qwen2.5-VL-7B-Instruct) is used for document type
    classification.
  - Both are served locally via vLLM. If both models run on the same
    vLLM instance, the endpoints will share the same host and port.
  - The endpoint must expose an OpenAI-compatible /chat/completions
    route, which vLLM provides by default.

STEP 6: Prepare Input Data

  Place PDF files in a directory. The pipeline processes all .pdf files
  found in the specified input folder.

  Example directory structure:

    input_pdfs/
      patient_report_1.pdf
      discharge_note_2.pdf

STEP 7: Run the Pipeline

  python main.py --input ./input_pdfs --output ./output

  Command-line arguments:

    --input    (required)  Path to folder containing PDF files.
    --output   (optional)  Path to output folder. Default: "output".
    --config   (optional)  Path to config file. Default: "config.yaml".

STEP 8: Review Output

  For each input PDF, two files are generated in the output directory:

    <filename>.<doc_type>.bundle.json
        The FHIR R4 Bundle in JSON format.

    <filename>.<doc_type>.bundle.validation.json
        Validation results. An empty "errors" array indicates a
        schema-compliant Bundle.


================================================================================
5. DEPENDENCIES
================================================================================

All Python dependencies are pinned in requirements.txt:

  Package            Version    Purpose
  ----------------   --------   -------------------------------------------
  jsonschema         4.26.0     JSON Schema validation (Draft 6)
  PyYAML             6.0.3      YAML parser
  requests           2.32.5     HTTP client
  pypdf              6.7.4      PDF text extraction
  PyMuPDF            1.27.1     PDF page rendering (page to image)
  Pillow             12.1.1     Image handling (PyMuPDF dependency)

Transitive dependencies installed automatically:

  Package                       Version
  ----------------------------  --------
  attrs                         25.4.0
  certifi                       2026.2.25
  charset-normalizer            3.4.4
  idna                          3.11
  jsonschema-specifications     2025.9.1
  referencing                   0.37.0
  rpds-py                       0.30.0
  urllib3                       2.6.3

Install all dependencies with:

  pip install -r requirements.txt

External dependencies (not installable via pip):

  - vLLM inference server running the two models listed in Section 3.
    Both models are deployed locally; no external API access is
    required.

Python version:

  - Developed and tested with Python 3.13.5
  - Minimum supported version: Python 3.10+

System requirements:

  - Operating System: macOS, Linux, or Windows
  - GPU with sufficient VRAM for vLLM model serving (or network
    access to a self-hosted vLLM instance on a separate machine)


================================================================================
6. IMPLEMENTATION DETAILS
================================================================================

6.1 PDF INGESTION (pipeline/pdf.py)
------------------------------------

  Text extraction is performed using pypdf (PdfReader). Each page's text
  content is extracted independently to preserve page-level granularity.

  Page rendering uses PyMuPDF (fitz) with a 2x scaling matrix to produce
  high-resolution PNG images. These images are base64-encoded for direct
  inclusion in VLM API requests as inline image_url content.

  Both text and image are sent to the VLM for each page. This dual-input
  strategy ensures that information embedded in tables, charts, stamps, or
  handwritten annotations (accessible only via the image) is captured
  alongside machine-readable text.

6.2 DOCUMENT CLASSIFICATION (pipeline/llm.py - classify_document)
-----------------------------------------------------------------

  The first page's image and the first 6,000 characters of extracted text
  are sent to the classification VLM. The model returns a JSON object with:

    - doc_type: "diagnostic_report" or "discharge_summary"
    - confidence: a float between 0 and 1
    - rationale: a short explanation

  A normalization layer (normalize_doc_type) handles variant spellings and
  falls back to keyword-based heuristics if the model returns an unexpected
  value. This guards against hallucinated or non-standard classifications.

6.3 STRUCTURED DATA EXTRACTION (pipeline/llm.py - extract_structured)
---------------------------------------------------------------------

  Each page is processed individually. The extraction VLM receives a
  document-type-specific prompt (defined in config.yaml) along with the
  page image and text. The prompt specifies the exact JSON schema the model
  should produce.

  For diagnostic reports, each page may yield one or more report objects,
  each containing patient information, facility details, practitioner
  information, report metadata, and a list of observations.

  For discharge summaries, each page yields patient information and
  summary sections (titled text blocks).

  Error Handling and Recovery:

    1. The raw LLM response is first parsed directly as JSON.
    2. If that fails, a regex-based extractor attempts to locate JSON
       within markdown fences or raw braces.
    3. If parsing still fails, a repair call is made to the LLM, asking
       it to reformat the content as valid JSON.
    4. If repair fails and text is available, the text is split into
       smaller chunks (configurable chunk_chars and chunk_overlap in
       config.yaml), and extraction is retried per chunk.

  All raw LLM responses that fail initial parsing are saved to a debug
  directory (output/llm_raw/) with timestamps for post-mortem analysis.

6.4 POST-EXTRACTION PROCESSING (pipeline/parser.py, pipeline/llm.py)
---------------------------------------------------------------------

  Diagnostic Reports:
    Reports extracted across multiple pages are collected into a single
    list. A deduplication pass (dedupe_reports) removes duplicate entries
    by comparing (patient_name, report_code, first_observation_name) tuples.

  Discharge Summaries:
    Sections extracted from different pages are merged by
    merge_discharge_summaries. Sections with identical titles are
    concatenated; unique sections are preserved as-is. Patient and
    facility information is taken from the first page's extraction.

6.5 FHIR BUNDLE CONSTRUCTION (pipeline/fhir.py)
------------------------------------------------

  The extracted data is transformed into FHIR R4-compliant resources:

  Diagnostic Report Bundles contain:
    - Patient (demographics, name, gender, date of birth)
    - DiagnosticReport (status, code, conclusion, dates, result references)
    - Observation (one per lab result: code, value, unit, reference range)
    - Practitioner (ordering/reporting clinician)
    - Organization (facility)
    - DocumentReference (link back to source PDF)

  Discharge Summary Bundles contain:
    - Patient (demographics)
    - Composition (type: Discharge Summary, dated, titled, with sections)
    - Practitioner
    - Organization
    - DocumentReference

  All Bundles use resourceType "Bundle" with type "collection".

  Resource IDs are either derived from extracted identifiers (sanitized to
  alphanumeric characters, hyphens, and dots, truncated to 64 characters)
  or generated as UUIDs when no identifier is available.

  Date fields are validated against ISO 8601 formats (YYYY-MM-DD or full
  datetime). Placeholder values such as "YYYY-MM-DD" are discarded.

  Gender values are normalized to the FHIR value set: male, female, other,
  unknown.

6.6 VALIDATION (pipeline/validation.py)
----------------------------------------

  Generated Bundles are validated against the official FHIR R4 JSON Schema
  (fhir.schema.json) using jsonschema's Draft6Validator with a RefResolver
  for handling internal $ref references within the schema.

  Validation errors are collected with their JSON paths and messages, and
  written to a separate .validation.json file alongside each Bundle.

  The validator supports optional extra schemas (configurable via
  nhcx_schema_paths in config.yaml) for additional conformance checks.

6.7 CONFIGURATION (config.yaml, pipeline/config.py)
----------------------------------------------------

  All prompts, model endpoints, and operational parameters are externalized
  in config.yaml. Environment variables are referenced using ${VAR_NAME}
  syntax and resolved at load time.

  This design allows:
    - Switching models without code changes
    - Tuning extraction prompts independently
    - Adjusting chunking parameters for different document lengths
    - Adding new document types by adding prompts and FHIR builders

6.8 PROJECT STRUCTURE
---------------------

  PS02-ABDM-HACKATHON/
  |
  |-- main.py                  Entry point; CLI interface
  |-- config.yaml              Pipeline configuration
  |-- fhir.schema.json         FHIR R4 validation schema
  |-- requirements.txt         Python dependencies
  |-- .env                     API credentials (not committed)
  |
  |-- pipeline/
  |   |-- __init__.py           Package exports
  |   |-- config.py             Configuration and env loading
  |   |-- pdf.py                PDF text extraction and rendering
  |   |-- llm.py                LLM classification and extraction
  |   |-- parser.py             Discharge summary merging
  |   |-- fhir.py               FHIR Bundle construction
  |   |-- validation.py         JSON Schema validation
  |   |-- utils.py              Shared utilities
  |
  |-- submission_input_data/    Sample input PDFs
  |   |-- Diagnostic Report/
  |   |-- Discharge Summary/
  |
  |-- final-fhir/              Reference output Bundles
  |   |-- Test 1.diagnostic_report.bundle.json
  |   |-- Test 1.discharge_summary.bundle.json
  |   |-- Test 2.diagnostic_report.bundle.json
  |   |-- Test 2.discharge_summary.bundle.json


================================================================================
END OF DOCUMENT
================================================================================
