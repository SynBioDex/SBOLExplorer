"""
The Sequence Ontology (SO) is_a hierarchy, so a question about a role also
covers its subclasses: a T7 RNA polymerase promoter is a promoter, and a part
whose role is SO:0001207 should be counted when someone asks for promoters.

so-hierarchy.json holds each term's name, exact and related synonyms and is_a
parents.
Rebuild it from an OBO release (SynBioHub ships one in lib/ontologies/) with:

    python ontology.py path/to/sequence-ontology.obo
"""
import json
import os
import re
import sys
from functools import lru_cache
from typing import Dict, List, Optional

HIERARCHY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'so-hierarchy.json')

# The two IRI forms SO roles take in SynBioHub data.
IRI_FORMS = ('http://identifiers.org/so/SO:{}', 'http://purl.obolibrary.org/obo/SO_{}')

# Above this many terms an expansion is too broad to be a useful role filter
# (sequence_feature covers almost the whole ontology).
MAX_EXPANSION = 100

# Roles common enough that saying "a kind of promoter" helps a reader; used to
# explain rarer subclass roles in retrieval context.
COMMON_ROLES = ['SO:0000167', 'SO:0000141', 'SO:0000316', 'SO:0000139', 'SO:0000057',
                'SO:0000704', 'SO:0000296', 'SO:0000627', 'SO:0000804', 'SO:0000155']

TERM_PATTERN = re.compile(r'SO[:_](\d{7})')

# Synthetic-biology names that SO spells differently or files under another
# term: SBOL uses ribosome_entry_site for RBSs, while SO's "RBS" synonym
# belongs to its subclass Shine_Dalgarno_sequence.
ALIASES = {
    'rbs': 'SO:0000139',
    'ribosome binding site': 'SO:0000139',
    't7 promoter': 'SO:0001207',
}


def parse_obo(text: str) -> Dict:
    """{'version', 'terms': {id: {'name', 'synonyms', 'parents'}}} from OBO text, without obsolete terms."""
    version = re.search(r'^data-version: (.*)$', text, re.M)
    terms = {}
    for stanza in re.split(r'^\[(?:Term|Typedef)\]$', text, flags=re.M)[1:]:
        term = re.search(r'^id: (SO:\d{7})$', stanza, re.M)
        if not term or re.search(r'^is_obsolete: true$', stanza, re.M):
            continue
        terms[term.group(1)] = {
            'name': re.search(r'^name: (.*)$', stanza, re.M).group(1).strip(),
            'synonyms': re.findall(r'^synonym: "([^"]+)" EXACT', stanza, re.M),
            'related': re.findall(r'^synonym: "([^"]+)" RELATED', stanza, re.M),
            'parents': re.findall(r'^is_a: (SO:\d{7})', stanza, re.M),
        }
    return {'version': version.group(1).strip() if version else None, 'terms': terms}


@lru_cache(maxsize=1)
def hierarchy() -> Dict:
    with open(HIERARCHY_PATH, 'r') as f:
        return json.load(f)


def terms() -> Dict[str, Dict]:
    return hierarchy()['terms']


@lru_cache(maxsize=1)
def children() -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for term, info in terms().items():
        for parent in info['parents']:
            out.setdefault(parent, []).append(term)
    return out


def normalize(text: str) -> str:
    return re.sub(r'[\s_-]+', ' ', text).strip().lower()


@lru_cache(maxsize=1)
def by_name() -> Dict[str, str]:
    """Normalized name or synonym -> term id; names win over exact synonyms, which win over related ones."""
    out = {}
    for kind in ('name', 'synonyms', 'related'):  # first claim of a text wins
        for term, info in sorted(terms().items()):
            for text in [info['name']] if kind == 'name' else info.get(kind, []):
                out.setdefault(normalize(text), term)
    return out


def resolve(text: str) -> Optional[str]:
    """SO id for 'promoter', 'SO:0000167', 'SO_0000167' or either IRI form; None if unknown."""
    match = TERM_PATTERN.search(text)
    if match:
        term = f'SO:{match.group(1)}'
        return term if term in terms() else None
    return ALIASES.get(normalize(text)) or by_name().get(normalize(text))


def descendants(term: str) -> List[str]:
    """Every subclass of term (not term itself), breadth first."""
    out, seen, queue = [], {term}, list(children().get(term, []))
    while queue:
        current = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        out.append(current)
        queue.extend(children().get(current, []))
    return out


def ancestors(term: str) -> List[str]:
    out, queue = [], list(terms().get(term, {}).get('parents', []))
    while queue:
        current = queue.pop(0)
        if current not in out:
            out.append(current)
            queue.extend(terms().get(current, {}).get('parents', []))
    return out


def iris(term: str) -> List[str]:
    number = term.split(':')[1]
    return [form.format(number) for form in IRI_FORMS]


def name(term: str) -> str:
    return terms().get(term, {}).get('name', term)


def kind_of(role_iri: str) -> Optional[str]:
    """'promoter' for a T7 promoter role IRI: the common role it is a subclass of, if any."""
    term = resolve(role_iri) if TERM_PATTERN.search(role_iri) else None
    if not term or term in COMMON_ROLES:
        return None
    for ancestor in ancestors(term):
        if ancestor in COMMON_ROLES:
            return name(ancestor)
    return None


def expand(text: str) -> str:
    """
    Text for the ontology_terms tool: the term, its subclasses and a SPARQL
    VALUES clause matching all of them in both IRI forms.
    Raises ValueError for an unknown term or one too broad to filter on.
    """
    term = resolve(text)
    if not term:
        raise ValueError(f'"{text}" is not a Sequence Ontology term name or id')
    subclasses = descendants(term)
    if len(subclasses) + 1 > MAX_EXPANSION:
        raise ValueError(f'{name(term)} ({term}) has {len(subclasses)} subclasses, too broad to filter on; '
                         'use a more specific term')
    lines = [f'{name(term)} ({term}) has {len(subclasses)} subclass(es) in the Sequence Ontology'
             f' (release {hierarchy().get("version")}).']
    lines += [f'  {t} {name(t)}' for t in [term] + subclasses]
    values = ' '.join(f'<{iri}>' for t in [term] + subclasses for iri in iris(t))
    lines += ['', 'To match parts with this role or any subclass, use in sparql_query:',
              f'VALUES ?role {{ {values} }} ?part sbol2:role ?role .']
    return '\n'.join(lines)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: python ontology.py path/to/sequence-ontology.obo')
    with open(sys.argv[1], 'r') as obo:
        parsed = parse_obo(obo.read())
    with open(HIERARCHY_PATH, 'w') as out:
        json.dump(parsed, out, indent=0, sort_keys=True)
    print(f'{len(parsed["terms"])} terms, release {parsed["version"]} -> {HIERARCHY_PATH}')
