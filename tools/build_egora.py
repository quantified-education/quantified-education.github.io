"""Build the public Egora vocabulary pages from Egora's ontology file.

Usage:
    python tools/build_egora.py path/to/backend/ontology/egora.yaml [--reference-release DIRECTORY]

Writes egora/index.html, one page per vocabulary under egora/<name>/,
egora.ttl and egora.jsonld. Only the public meaning of each term is copied:
labels, definitions, relationship ends and published mappings. Storage
details, aliases, legacy values and agent tool text stay in Egora.

The identifiers are permanent. A key, once published, keeps its meaning;
a retired term is marked deprecated, never reused.
"""

from __future__ import annotations

import argparse
import html
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://w3id.org/quantified-education/egora"
NS = Namespace(BASE + "#")
SCHEMA = Namespace("https://schema.org/")
VERSION = "0.1.0"
TITLE = "Egora course ontology"
SITE = "https://quantified-education.github.io"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
LICENSE_NAME = "CC BY 4.0"

DESCRIPTION = (
    "The classes, relationships and controlled vocabularies Egora uses to "
    "describe a teacher's course: outcomes and their success criteria, "
    "modules, activities, resources, and their alignment to official "
    "curricula. Egora reuses an existing term wherever one exists "
    "(schema.org, SKOS, Web Annotation) and defines its own only where none "
    "does."
)

# Teacher-facing names for the predicate families and cardinalities.
FAMILY_LABELS = {
    "navigation": "Navigation",
    "provenance": "Provenance",
    "structure": "Structure",
    "subject": "Subject",
    "intent": "Intent",
    "gate": "Prerequisite",
    "coverage": "Coverage",
}
CARDINALITY = {
    "zero_or_more": "zero or more",
    "zero_or_one": "at most one",
    "exactly_one": "exactly one",
}


def is_url(value: object) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def reused_namespace(vocab: dict) -> str | None:
    """A vocabulary whose values are terms of an existing namespace."""
    mapping = vocab.get("mapping")
    if is_url(mapping) and mapping.endswith(("#", "/")):
        return mapping
    return None


def local_name(vocab_key: str, value_key: str) -> str:
    prefix = vocab_key + ":"
    return value_key[len(prefix):] if value_key.startswith(prefix) else value_key


def egora_term(key: str, predicate: dict) -> bool:
    """The historical URN and its permanent IRI describe the same Egora property."""
    return predicate.get("term") in {f"urn:egora:predicate:{key}", str(NS[key])}


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def link(value: str) -> str:
    if is_url(value):
        return f'<a href="{esc(value)}">{esc(value)}</a>'
    return esc(value)


def class_link(key: str, classes: dict, prefix: str = "") -> str:
    if key == "any":
        return "any item"
    label = classes.get(key, {}).get("label", key)
    return f'<a href="{prefix}#{esc(key)}">{esc(label)}</a>'


def page(title: str, body: str, depth: int, description: str) -> str:
    up = "../" * depth
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="stylesheet" href="{up}assets/style.css">
<link rel="alternate" type="text/turtle" href="{up}egora.ttl">
<link rel="alternate" type="application/ld+json" href="{up}egora.jsonld">
</head>
<body>
<header class="site"><a href="{up}">Quantified Education</a></header>
<main>
{body}
</main>
<footer class="site">
<p>Egora vocabulary definitions are published by Quantified Education under
<a href="{LICENSE}">{LICENSE_NAME}</a>. Identifiers under
<code>https://w3id.org/quantified-education/</code> are permanent and
redirect here.</p>
</footer>
</body>
</html>
"""


def build_graph(model: dict, modified: str) -> Graph:
    g = Graph(bind_namespaces="none")
    g.bind("rdf", RDF)
    g.bind("rdfs", RDFS)
    g.bind("egora", NS)
    g.bind("schema", SCHEMA)
    g.bind("skos", SKOS)
    g.bind("dcterms", DCTERMS)
    g.bind("owl", OWL)
    onto = URIRef(BASE)
    g.add((onto, RDF.type, OWL.Ontology))
    g.add((onto, DCTERMS.title, Literal(TITLE, lang="en")))
    g.add((onto, DCTERMS.description, Literal(DESCRIPTION, lang="en")))
    g.add((onto, DCTERMS.publisher, Literal("Quantified Education")))
    g.add((onto, DCTERMS.license, URIRef(LICENSE)))
    g.add((onto, DCTERMS.modified, Literal(modified)))
    g.add((onto, OWL.versionInfo, Literal(VERSION)))

    classes = model["classes"]
    for key, item in classes.items():
        iri = NS[key]
        g.add((iri, RDF.type, OWL.Class))
        g.add((iri, RDFS.label, Literal(item["label"], lang="en")))
        g.add((iri, SKOS.definition, Literal(item["definition"], lang="en")))
        g.add((iri, RDFS.isDefinedBy, onto))

    for key, item in model["predicates"].items():
        if not egora_term(key, item):
            continue
        iri = NS[key]
        g.add((iri, RDF.type, OWL.ObjectProperty))
        g.add((iri, RDFS.label, Literal(item["label"], lang="en")))
        g.add((iri, SKOS.definition, Literal(item["claims"], lang="en")))
        g.add((iri, SKOS.scopeNote, Literal("Does not establish " + lower_first(item["does_not_prove"]), lang="en")))
        g.add((iri, RDFS.isDefinedBy, onto))
        for end, prop in (("source_classes", SCHEMA.domainIncludes), ("target_classes", SCHEMA.rangeIncludes)):
            for cls in item.get(end, []):
                if cls != "any":
                    g.add((iri, prop, NS[cls]))

    for vkey, vocab in model["vocabularies"].items():
        if reused_namespace(vocab):
            continue
        scheme = URIRef(f"{BASE}/{vkey}")
        g.add((scheme, RDF.type, SKOS.ConceptScheme))
        g.add((scheme, SKOS.prefLabel, Literal(vocab["label"], lang="en")))
        g.add((scheme, SKOS.definition, Literal(vocab["definition"], lang="en")))
        g.add((scheme, RDFS.isDefinedBy, onto))
        if vocab.get("retired"):
            g.add((scheme, OWL.deprecated, Literal(True)))
        mapping = vocab.get("mapping")
        if is_url(mapping):
            g.add((scheme, RDFS.seeAlso, URIRef(mapping)))
        elif mapping:
            g.add((scheme, SKOS.scopeNote, Literal("Based on " + mapping, lang="en")))
        for value_key, value in (vocab.get("values") or {}).items():
            concept = URIRef(f"{BASE}/{vkey}#{local_name(vkey, value_key)}")
            g.add((concept, RDF.type, SKOS.Concept))
            g.add((concept, SKOS.inScheme, scheme))
            g.add((concept, SKOS.topConceptOf, scheme))
            g.add((scheme, SKOS.hasTopConcept, concept))
            g.add((concept, SKOS.prefLabel, Literal(value["label"], lang="en")))
            g.add((concept, SKOS.definition, Literal(value["definition"], lang="en")))
            g.add((concept, SKOS.notation, Literal(value_key)))
            if vocab.get("retired") or value.get("retired"):
                g.add((concept, OWL.deprecated, Literal(True)))
            parent_vocab = {"learning_kind": "learning_family", "task_type": "activity_format"}.get(vkey)
            if parent_vocab and value.get("broader"):
                g.add((concept, SKOS.broader, URIRef(f"{BASE}/{parent_vocab}#{value['broader']}")))
            if value.get("mapping"):
                if is_url(value["mapping"]):
                    g.add((concept, RDFS.seeAlso, URIRef(value["mapping"])))
                else:
                    g.add((concept, SKOS.scopeNote, Literal("Corresponds to " + value["mapping"], lang="en")))
    return g


BC_SCHEME = NS["bc-curriculum"]


def retain_reference_scheme(old: Graph, graph: Graph) -> None:
    """The installed B.C. release is supplied separately from the ontology YAML."""
    if (BC_SCHEME, RDF.type, SKOS.ConceptScheme) not in old:
        return
    # The scheme describes the incoming edition. Its earlier items remain resolvable.
    graph.remove((BC_SCHEME, None, None))
    for triple in old.triples((BC_SCHEME, None, None)):
        graph.add(triple)
    for subject in old.subjects(SKOS.inScheme, BC_SCHEME):
        if not re.fullmatch(re.escape(BASE) + r"#bc-[0-9a-f]{64}", str(subject)):
            raise ValueError("Unexpected identifier in the B.C. scheme.")
        incoming = set(old.triples((subject, None, None)))
        previous = set(graph.triples((subject, None, None)))
        if previous and previous != incoming:
            raise ValueError(f"Conflicting published reference item: {subject}")
        for triple in incoming:
            graph.add(triple)


def reference_section(graph: Graph) -> str:
    if (BC_SCHEME, RDF.type, SKOS.ConceptScheme) not in graph:
        return ""
    rows = []
    for subject in sorted(graph.subjects(SKOS.inScheme, BC_SCHEME)):
        wording = graph.value(subject, SKOS.prefLabel)
        credit = graph.value(subject, DCTERMS.creator)
        source = str(graph.value(subject, DCTERMS.source) or "")
        location = urlsplit(source)
        if (not wording or str(credit) != "B.C. Ministry of Education and Child Care" or location.scheme != "https" or location.netloc != "curriculum.gov.bc.ca"
                or not location.path.startswith("/curriculum/")):
            raise ValueError(f"Missing attributed Ministry wording or official source on {subject}.")
        anchor = str(subject).split("#", 1)[1]
        rows.append(f'<li id="{esc(anchor)}">{esc(wording)} — <a href="{esc(source)}">{esc(credit)}</a></li>')
    return ('<section id="bc-curriculum"><h2>B.C. Curriculum</h2>'
            '<p>Curriculum wording is credited to the Ministry under the rights recorded in the reference edition.</p>'
            '<ul>' + "\n".join(rows) + '</ul></section>')


def overview(model: dict, graph: Graph) -> str:
    classes = model["classes"]
    predicates = model["predicates"]
    vocabularies = model["vocabularies"]

    class_rows = "\n".join(
        f'<tr id="{esc(k)}"><td><a class="anchor" href="#{esc(k)}">{esc(v["label"])}</a>'
        f'<div class="iri">{esc(BASE)}#{esc(k)}</div></td><td>{esc(v["definition"])}</td></tr>'
        for k, v in classes.items()
    )

    own_rows = []
    reused_rows = []
    for key, item in predicates.items():
        ends = (
            f'{", ".join(class_link(c, classes) for c in item.get("source_classes", []))} → '
            f'{", ".join(class_link(c, classes) for c in item.get("target_classes", []))}'
        )
        limits = (
            f'<p>{esc(item["claims"])}</p>'
            f'<p class="note">Does not establish {esc(lower_first(item["does_not_prove"]))}</p>'
        )
        meta = (
            f'{esc(FAMILY_LABELS.get(item.get("family"), item.get("family", "")))} · '
            f'{esc(CARDINALITY.get(item.get("cardinality"), item.get("cardinality", "")))} · '
            f'inverse: {esc(item.get("inverse_label", ""))}'
        )
        if egora_term(key, item):
            own_rows.append(
                f'<tr id="{esc(key)}"><td><a class="anchor" href="#{esc(key)}">{esc(item["label"])}</a>'
                f'<div class="iri">{esc(BASE)}#{esc(key)}</div></td>'
                f'<td>{limits}<p class="meta">{ends}</p><p class="meta">{meta}</p></td></tr>'
            )
        else:
            reused_rows.append(
                f'<tr><td>{esc(item["label"])}<div class="iri">{link(item["term"])}</div></td>'
                f'<td>{limits}<p class="meta">{ends}</p><p class="meta">{meta}</p></td></tr>'
            )

    vocab_items = "\n".join(
        f'<li><a href="{esc(k)}/">{esc(v["label"])}</a> — {esc(v["definition"])}'
        + (" <span class=\"tag\">reuses " + esc(reused_namespace(v)) + "</span>" if reused_namespace(v) else "")
        + "</li>"
        for k, v in vocabularies.items()
    )

    body = f"""
<h1>{TITLE}</h1>
<p class="lede">{esc(DESCRIPTION)}</p>
<dl class="facts">
<dt>Namespace</dt><dd><code>{BASE}#</code></dd>
<dt>Version</dt><dd>{VERSION} (draft; terms may be added, and a published term keeps its meaning)</dd>
<dt>Machine-readable</dt><dd><a href="../egora.ttl">Turtle</a> · <a href="../egora.jsonld">JSON-LD</a></dd>
</dl>

<h2 id="classes">Classes</h2>
<table><thead><tr><th>Class</th><th>Definition</th></tr></thead><tbody>
{class_rows}
</tbody></table>

<h2 id="relationships">Relationships Egora defines</h2>
<p>Each relationship records what a teacher or author declared. The second
line says what the link does not establish on its own.</p>
<table><thead><tr><th>Relationship</th><th>Meaning</th></tr></thead><tbody>
{"".join(own_rows)}
</tbody></table>

<h2 id="reused">Relationships Egora reuses</h2>
<p>Where an existing term means the same thing, Egora uses it rather than
defining its own.</p>
<table><thead><tr><th>Relationship</th><th>Meaning</th></tr></thead><tbody>
{"".join(reused_rows)}
</tbody></table>

<h2 id="vocabularies">Vocabularies</h2>
<p>Each vocabulary is a SKOS concept scheme with its own page. A value's
identifier is the vocabulary's address followed by <code>#</code> and the
value's key.</p>
<ul class="vocabs">
{vocab_items}
</ul>
{reference_section(graph)}
"""
    return page(TITLE, body, 1, DESCRIPTION)


def vocabulary_page(vkey: str, vocab: dict) -> str:
    reused = reused_namespace(vocab)
    scheme = f"{BASE}/{vkey}"
    values = vocab.get("values") or {}
    rows = []
    for value_key, value in values.items():
        local = local_name(vkey, value_key)
        iri = f"{reused}{value_key}" if reused else f"{scheme}#{local}"
        mapping = f'<p class="meta">Corresponds to {link(value["mapping"])}</p>' if value.get("mapping") else ""
        retired = '<p class="note">Retired. Kept for historical records.</p>' if vocab.get("retired") or value.get("retired") else ""
        rows.append(
            f'<tr id="{esc(local)}"><td><a class="anchor" href="#{esc(local)}">{esc(value["label"])}</a>'
            f'<div class="iri">{link(iri) if reused else esc(iri)}</div>'
            f'<div class="meta">Stored as <code>{esc(value_key)}</code></div></td>'
            f'<td>{esc(value["definition"])}{retired}{mapping}</td></tr>'
        )
    facts = [
        f"<dt>Identifier</dt><dd><code>{esc(scheme)}</code></dd>" if not reused else
        f"<dt>Values</dt><dd>Terms of {link(reused)}; Egora defines no identifiers of its own here.</dd>",
        "<dt>List</dt><dd>" + ("Closed: only these values are accepted." if vocab.get("closed") else "Open: these are suggestions, and other values are accepted.") + "</dd>",
    ]
    if vocab.get("retired"):
        facts.append("<dt>Status</dt><dd>Retired. Published identifiers remain available.</dd>")
    mapping = vocab.get("mapping")
    if mapping and not reused:
        facts.append(f"<dt>Based on</dt><dd>{link(mapping)}</dd>")
    for scale, levels in (vocab.get("levels_by_scale") or {}).items():
        label = values.get(scale, {}).get("label", scale)
        facts.append(f"<dt>{esc(label)} levels</dt><dd>{esc(', '.join(levels))}</dd>")
    table = (
        f"<table><thead><tr><th>Value</th><th>Definition</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        if rows else
        "<p>This vocabulary has no fixed values. Values are recorded as the issuer or teacher gives them.</p>"
    )
    body = f"""
<p class="crumb"><a href="../">{TITLE}</a> › Vocabularies</p>
<h1>{esc(vocab["label"])}</h1>
<p class="lede">{esc(vocab["definition"])}</p>
<dl class="facts">{''.join(facts)}</dl>
{table}
"""
    return page(f'{vocab["label"]} · {TITLE}', body, 2, vocab["definition"])


class _Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        self.ids.update(value for key, value in attrs if key == "id")


def check_anchors(g: Graph) -> None:
    """Every Egora IRI must land on an element with that id."""
    pages = {}
    for subject in set(g.subjects()):
        iri = str(subject)
        if not iri.startswith(BASE) or iri == BASE:
            continue
        rest = iri[len(BASE):]
        if rest.startswith("#"):
            path, anchor = ROOT / "egora" / "index.html", rest[1:]
        else:
            name, _, anchor = rest[1:].partition("#")
            path = ROOT / "egora" / name / "index.html"
        if path not in pages:
            parser = _Anchors()
            parser.feed(path.read_text(encoding="utf-8"))
            parser.close()
            pages[path] = parser.ids
        if anchor and anchor not in pages[path]:
            raise SystemExit(f"{iri} has no anchor in {path}")


def published(g: Graph) -> set[str]:
    return {str(s) for s in g.subjects() if str(s).startswith(BASE)}


def without_modified(g: Graph) -> Graph:
    copy = Graph()
    for triple in g:
        if triple[1] != DCTERMS.modified:
            copy.add(triple)
    return copy


def main(source: str, reference_release: Path | None = None) -> None:
    model = yaml.safe_load(Path(source).read_text(encoding="utf-8"))
    g = build_graph(model, datetime.now(timezone.utc).date().isoformat())

    turtle = ROOT / "egora.ttl"
    old = Graph().parse(turtle) if turtle.exists() else Graph()
    retain_reference_scheme(old, g)
    if reference_release is not None:
        if reference_release.resolve() == ROOT.resolve():
            raise ValueError("Stage the release in a separate directory to preserve the published ledger.")
        release = Graph().parse(reference_release / "egora.ttl")
        jsonld = Graph().parse(reference_release / "egora.jsonld", format="json-ld")
        if not isomorphic(release, jsonld) or (BC_SCHEME, RDF.type, SKOS.ConceptScheme) not in release:
            raise ValueError("The staged Turtle and JSON-LD must agree and contain the B.C. reference edition.")
        retain_reference_scheme(release, g)
        # Refuse to discard information in the author's release due to publisher drift.
        unsupported = release - g
        if any(p != DCTERMS.modified for _, p, _ in unsupported):
            raise ValueError("The staged release contains terms or facts absent from the supplied ontology.")
    if len(old):
        # A published identifier is permanent: refuse a build that drops one.
        missing = sorted(published(old) - published(g))
        if missing:
            raise SystemExit(
                "These published identifiers would disappear. Keep the term, "
                "marked deprecated, rather than removing or renaming it:\n  "
                + "\n  ".join(missing)
            )
        # Keep the old date when nothing public changed, so the build is a no-op.
        if isomorphic(without_modified(old), without_modified(g)):
            stamp = old.value(URIRef(BASE), DCTERMS.modified)
            if stamp is not None:
                g.set((URIRef(BASE), DCTERMS.modified, stamp))

    out = ROOT / "egora"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(overview(model, g), encoding="utf-8")
    for vkey, vocab in model["vocabularies"].items():
        folder = out / vkey
        folder.mkdir(exist_ok=True)
        (folder / "index.html").write_text(vocabulary_page(vkey, vocab), encoding="utf-8")
    turtle.write_text(g.serialize(format="turtle"), encoding="utf-8", newline="\n")
    data = json.loads(g.serialize(format="json-ld", auto_compact=True))
    data["@graph"].sort(key=lambda node: node["@id"])
    (ROOT / "egora.jsonld").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    check_anchors(g)
    print(f"{len(set(g.subjects()))} subjects, {len(g)} triples")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ontology")
    parser.add_argument("--reference-release", type=Path, help="Directory containing the staged Turtle and JSON-LD.")
    args = parser.parse_args()
    main(args.ontology, args.reference_release)
