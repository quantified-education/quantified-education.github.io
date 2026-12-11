"""Check public identifier continuity across the switch to W3ID."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import yaml
from rdflib import Graph, Literal, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import DCTERMS, OWL, RDF, SKOS

import build_egora as build


class PermanentIdentifiers(unittest.TestCase):
    def test_existing_release_survives_canonical_names_and_rejects_removed_terms(self):
        local = ("aligns_to", "links_to", "practises", "requires", "targets", "uses", "variant_of")
        description = dict(label="Uses", claims="Uses a resource.", does_not_prove="Mastery.")
        model = dict(classes={}, vocabularies={}, predicates={
            key: dict(description, term="urn:egora:predicate:" + key) for key in local
        })
        model["predicates"]["part_of"] = dict(description, term="https://schema.org/isPartOf")
        with TemporaryDirectory() as directory, patch.object(build, "ROOT", Path(directory)):
            source = Path(directory) / "ontology.yaml"
            def publish():
                source.write_text(yaml.safe_dump(model), encoding="utf-8")
                build.main(str(source))

            publish()
            turtle = Path(directory) / "egora.ttl"
            previous = Graph().parse(turtle)
            for key in local:
                model["predicates"][key]["term"] = str(build.NS[key])
            publish()
            self.assertTrue(isomorphic(previous, Graph().parse(turtle)))
            self.assertNotIn((build.NS.part_of, RDF.type, OWL.ObjectProperty), previous)
            markup = (Path(directory) / "egora/index.html").read_text("utf-8")
            for key in local:
                self.assertIn(f'id="{key}"', markup)
            self.assertNotIn('id="part_of"', markup)
            del model["predicates"]["uses"]
            with self.assertRaisesRegex(SystemExit, r"#uses"):
                publish()

    def test_installed_reference_edition_keeps_attribution_and_working_anchors(self):
        item = build.NS["bc-" + "a" * 64]
        source = URIRef("https://curriculum.gov.bc.ca/curriculum/synthetic/k/example")
        with TemporaryDirectory() as directory, patch.object(build, "ROOT", Path(directory)):
            root = Path(directory)
            model = dict(classes={}, vocabularies={}, predicates={})
            ontology = root / "ontology.yaml"
            ontology.write_text(yaml.safe_dump(model), encoding="utf-8")
            installed = build.build_graph(model, "2026-12-10")
            installed.add((build.BC_SCHEME, RDF.type, SKOS.ConceptScheme))
            for predicate, obj in [(RDF.type, SKOS.Concept), (SKOS.inScheme, build.BC_SCHEME),
                                   (SKOS.prefLabel, Literal("Synthetic <example>")), (DCTERMS.source, source),
                                   (DCTERMS.creator, Literal("Synthetic credit")), (DCTERMS.rights, Literal("Fixture only"))]:
                installed.add((item, predicate, obj))
            installed.serialize(root / "egora.ttl", format="turtle")
            build.main(str(ontology))
            rebuilt = Graph().parse(root / "egora.ttl")
            self.assertTrue(isomorphic(installed, rebuilt))
            self.assertTrue(isomorphic(rebuilt, Graph().parse(root / "egora.jsonld", format="json-ld")))
            html = (root / "egora/index.html").read_text("utf-8")
            self.assertIn('Synthetic &lt;example&gt;', html)
            self.assertIn(f'<a href="{source}">Synthetic credit</a>', html)
            damaged = Graph().parse(root / "egora.ttl")
            damaged.remove((item, DCTERMS.source, None))
            with self.assertRaisesRegex(ValueError, "official source"):
                build.reference_section(damaged)


if __name__ == "__main__":
    unittest.main()
