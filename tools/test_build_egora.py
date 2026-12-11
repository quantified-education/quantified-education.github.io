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
                                   (SKOS.prefLabel, Literal("Synthetic <example>\nSecond line")), (DCTERMS.source, source),
                                   (DCTERMS.creator, Literal("B.C. Ministry of Education and Child Care")), (DCTERMS.rights, Literal("Fixture only"))]:
                installed.add((item, predicate, obj))
            installed.serialize(root / "egora.ttl", format="turtle")
            build.main(str(ontology))
            rebuilt = Graph().parse(root / "egora.ttl")
            self.assertTrue(isomorphic(installed, rebuilt))
            self.assertTrue(isomorphic(rebuilt, Graph().parse(root / "egora.jsonld", format="json-ld")))
            html = (root / "egora/index.html").read_text("utf-8")
            self.assertIn('Synthetic &lt;example&gt;', html)
            self.assertIn(f'<a href="{source}">B.C. Ministry of Education and Child Care</a>', html)
            # Install another version without overwriting the published baseline.
            staged = root / "incoming"
            staged.mkdir()
            new_item = build.NS["bc-" + "b" * 64]
            latest = build.build_graph(model, "2026-12-12")
            latest.add((build.BC_SCHEME, RDF.type, SKOS.ConceptScheme))
            latest.add((build.BC_SCHEME, OWL.versionInfo, Literal("second")))
            for _, predicate, obj in installed.triples((item, None, None)):
                latest.add((new_item, predicate, obj))
            latest.serialize(staged / "egora.ttl", format="turtle")
            latest.serialize(staged / "egora.jsonld", format="json-ld")
            build.main(str(ontology), staged)
            build.main(str(ontology))
            combined = Graph().parse(root / "egora.ttl")
            self.assertEqual({item, new_item}, set(combined.subjects(SKOS.inScheme, build.BC_SCHEME)))
            self.assertEqual(set(combined.objects(build.BC_SCHEME, OWL.versionInfo)), {Literal("second")})
            self.assertTrue(isomorphic(combined, Graph().parse(root / "egora.jsonld", format="json-ld")))
            markup = (root / "egora/index.html").read_text("utf-8")
            for term in (item, new_item):
                self.assertIn(f'id="{str(term).split("#")[1]}"', markup)
            latest.set((new_item, DCTERMS.creator, Literal("Incorrect credit")))
            with self.assertRaisesRegex(ValueError, "official source"):
                build.reference_section(latest)
            latest.serialize(staged / "egora.ttl", format="turtle")
            with self.assertRaisesRegex(ValueError, "must agree"):
                build.main(str(ontology), staged)
            damaged = Graph().parse(root / "egora.ttl")
            damaged.remove((item, DCTERMS.source, None))
            with self.assertRaisesRegex(ValueError, "official source"):
                build.reference_section(damaged)


if __name__ == "__main__":
    unittest.main()
