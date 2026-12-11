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
B.C. reference editions retain their item-level Ministry credit, official links
and rights. Leave the published root files in place. Stage the verified
`backend/ontology/public/egora.ttl` and `egora.jsonld` together in a separate
directory, or point directly at the matching Egora checkout:

```bash
python tools/build_egora.py ../egora-antigravity/backend/ontology/egora.yaml --reference-release ../egora-antigravity/backend/ontology/public
```

The publisher validates both serializations, carries forward previously
published identifiers and writes the new pages and root RDF files. Subsequent
YAML-only builds preserve the installed reference concepts.
