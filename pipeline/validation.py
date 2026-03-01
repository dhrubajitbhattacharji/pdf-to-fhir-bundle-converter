import json
from typing import List, Optional

from jsonschema import Draft6Validator, RefResolver


def validate_bundle(
    bundle: dict,
    fhir_schema_path: str,
    extra_schema_paths: Optional[List[str]] = None
) -> List[dict]:
    
    errors = []
    
    # Load and validate against main FHIR schema
    with open(fhir_schema_path, "r", encoding="utf-8") as f:
        fhir_schema = json.load(f)
    
    resolver = RefResolver.from_schema(fhir_schema)
    
    if bundle.get("resourceType") == "Bundle":
        validator = Draft6Validator(fhir_schema["definitions"]["Bundle"], resolver=resolver)
    else:
        validator = Draft6Validator(fhir_schema, resolver=resolver)
    
    for error in sorted(validator.iter_errors(bundle), key=str):
        errors.append({
            "path": "/" + "/".join([str(p) for p in error.path]),
            "message": error.message,
        })

    for schema_path in extra_schema_paths or []:
        with open(schema_path, "r", encoding="utf-8") as f:
            schema = json.load(f)
        extra_validator = Draft6Validator(schema)
        for error in sorted(extra_validator.iter_errors(bundle), key=str):
            errors.append({
                "path": "/" + "/".join([str(p) for p in error.path]),
                "message": error.message,
                "schema": schema_path,
            })

    return errors


def validate_resource(resource: dict, fhir_schema_path: str, resource_type: str) -> List[dict]:
    errors = []
    
    with open(fhir_schema_path, "r", encoding="utf-8") as f:
        fhir_schema = json.load(f)
    
    resolver = RefResolver.from_schema(fhir_schema)
    
    if resource_type in fhir_schema.get("definitions", {}):
        validator = Draft6Validator(
            fhir_schema["definitions"][resource_type],
            resolver=resolver
        )
        for error in sorted(validator.iter_errors(resource), key=str):
            errors.append({
                "path": "/" + "/".join([str(p) for p in error.path]),
                "message": error.message,
            })
    else:
        errors.append({
            "path": "/",
            "message": f"Unknown resource type: {resource_type}"
        })
    
    return errors
