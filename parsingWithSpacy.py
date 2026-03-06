
import re
from typing import List, Optional, Tuple

# try to import spaCy; if not present, skip spaCy fallback
try:
    import spacy
    _SPACY = True
    _NLP = spacy.load("en_core_web_sm")
except Exception:
    _SPACY = False
    _NLP = None

RULE_RE = re.compile(r'^(.+?)\s+has\s+symptoms\s+(.+)$', flags=re.I)

def rule_parse(line: str) -> Optional[Tuple[str, List[str]]]:
    s = line.strip().rstrip('.')
    m = RULE_RE.match(s)
    if not m:
        return None
    disease = m.group(1).strip()
    symptoms = [x.strip() for x in m.group(2).split(',') if x.strip()]
    return disease, symptoms

def spacy_parse(line: str) -> Optional[Tuple[str, List[str]]]:
    if not _SPACY or _NLP is None:
        return None
    doc = _NLP(line)
    text_lower = line.lower()
    if 'symptom' in text_lower:
        # take text after 'symptom' keyword
        tail = text_lower.split('symptom', 1)[1]
        tail = re.sub(r'^[\s:,-]+', '', tail)
        syms = [t.strip(" .;,:") for t in re.split(r',|\band\b|\bor\b', tail) if t.strip()]
        # disease: take chunk before 'has'
        disease = None
        for token in doc:
            if token.lower_ == 'has':
                disease = doc[:token.i].text.strip()
                break
        if not disease:
            disease = next((nc.text for nc in doc.noun_chunks), None)
        if disease:
            return disease, syms
    # fallback: use first noun chunk as disease and collect nouns as symptoms
    disease = next((nc.text for nc in doc.noun_chunks), None)
    if not disease:
        return None
    sym_candidates = [token.text for token in doc if token.pos_ in ("NOUN","PROPN") and token.text.lower() != disease.lower()]
    return disease, sym_candidates

def extract_from_file(path: str = 'knowledge.txt') -> List[Tuple[str, List[str]]]:
    results: List[Tuple[str, List[str]]] = []
    with open(path, encoding='utf-8') as f:
        for lineno, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            parsed = rule_parse(line)
            if not parsed:
                parsed = spacy_parse(line)
                if parsed:
                    print(f"[INFO] spaCy fallback used for line {lineno}")
            if not parsed:
                print(f"[WARN] Could not parse line {lineno}: {line}")
            else:
                disease, syms = parsed
                # clean / title-case entries for nicer display
                disease_clean = disease.strip().title()
                syms_clean = [s.strip().title() for s in syms if s and s.strip()]
                results.append((disease_clean, syms_clean))
    return results

if __name__ == "__main__":
    pairs = extract_from_file('knowledge.txt')
    for d, s in pairs:
        print(d, "->", s)