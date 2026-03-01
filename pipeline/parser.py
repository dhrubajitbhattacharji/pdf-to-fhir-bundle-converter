def merge_discharge_summaries(reports: list) -> dict:
    if not reports:
        return {}
    
    if len(reports) == 1:
        return reports[0]
    
    merged = reports[0].copy()
    all_sections = []
    seen_titles = set()
    
    for report in reports:
        summary = report.get("summary", {})
        for section in summary.get("sections", []):
            title = section.get("title", "").lower()
            text = section.get("text", "")
            
            if title not in seen_titles:
                all_sections.append(section)
                seen_titles.add(title)
            else:
                for existing in all_sections:
                    if existing.get("title", "").lower() == title:
                        existing["text"] = existing.get("text", "") + "\n\n" + text
                        break
    
    merged["summary"]["sections"] = all_sections
    return merged
