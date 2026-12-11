# Quantified Education identifiers

The public home of Quantified Education's open vocabularies, served at
<https://quantified-education.github.io/>. Permanent identifiers under
`https://w3id.org/quantified-education/` redirect here.

| Path | What it is |
| --- | --- |
| `egora/` | The Egora course ontology: one page for classes and relationships, one page per vocabulary |
| `egora.ttl`, `egora.jsonld` | The same terms as Turtle and JSON-LD |
| `tools/build_egora.py` | Regenerates all of the above from Egora's ontology file |

## Rules

- A published identifier keeps its meaning. A term that is no longer used is
  marked deprecated, never deleted or reused for something else.
- Moving this site to another address means changing only the w3id redirect,
  never the identifiers.
- The pages are generated. Change Egora's ontology file and rebuild rather
  than editing the HTML by hand.

## Rebuilding

Egora's CI rebuilds and pushes this site automatically whenever its ontology
file changes on `master` (`.github/workflows/publish-vocabulary.yml` in Egora's
repository). It writes with a deploy key limited to this repository. To rebuild
by hand:

```bash
pip install rdflib pyyaml
python tools/build_egora.py path/to/backend/ontology/egora.yaml
```

The build fails if any published identifier has no matching anchor on its page,
or if a change would remove an identifier that is already published. When
nothing public changed, the build leaves every file as it was.

The ontology's own definitions are published under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
A separately installed B.C. reference edition retains its item-level Ministry
credit, official links and rights. To install an edition, copy the verified
`backend/ontology/public/egora.ttl` and `egora.jsonld` from Egora to the
root of this repository and run the builder with the matching ontology YAML.
Subsequent vocabulary builds preserve the installed reference concepts.
