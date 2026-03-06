
import re
from typing import List, Optional, Tuple

LINE_RE = re.compile(r'^\s*(?P<disease>.+?)\s+has\s+symptoms\s+(?P<symptoms>.+)$', flags=re.IGNORECASE)

def parse_line(line: str) -> Optional[Tuple[str, List[str]]]:
    """
    Parse a single line and return (disease, [symptoms]) or None if parsing fails.
    Examples handled:
      "Flu has symptoms Fever, Cough."
      "Appendicitis has symptoms Abdominal Pain (lower right), Nausea, Fever."
    """
    if line is None:
        return None
    text = line.strip()
    if not text:
        return None

    # Remove trailing period or extra whitespace
    if text.endswith('.'):
        text = text[:-1].strip()

    m = LINE_RE.match(text)
    if not m:
        return None

    disease = m.group('disease').strip()
    symptoms_part = m.group('symptoms').strip()

    # Split symptoms by commas, semicolons, " and ", or pipe character
    raw_symptoms = re.split(r',|;|\s+and\s+|\|', symptoms_part, flags=re.IGNORECASE)
    symptoms = [s.strip() for s in raw_symptoms if s and s.strip()]

    return disease, symptoms


def read_file(path: str = 'knowledge.txt') -> List[Tuple[str, List[str]]]:
    """
    Read the knowledge file and return a list of (disease, [symptom,...]).
    Prints a warning for lines that cannot be parsed.
    """
    entries: List[Tuple[str, List[str]]] = []
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            for lineno, line in enumerate(fh, start=1):
                parsed = parse_line(line)
                if parsed:
                    entries.append(parsed)
                else:
                    # keep warning simple and readable
                    print(f"[WARNING] Could not parse line {lineno}: {line.strip()}")
    except FileNotFoundError:
        raise

    return entries


# Quick local test when running this module directly
if __name__ == "__main__":
    # simple demo: parse and print entries from knowledge.txt
    try:
        data = read_file('knowledge.txt')
        print(f"Parsed {len(data)} entries.")
        for disease, symptoms in data:
            print(f"- {disease}: {symptoms}")
    except FileNotFoundError:
        print("knowledge.txt not found in current directory.")