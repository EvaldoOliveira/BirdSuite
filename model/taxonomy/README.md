# model/taxonomy

`clements_to_avilist.json` is the one conversion table of the station's names to **AviList v2026**, the taxonomy of
BirdNET+ V3.0 (US-168). It is read by `scripts/taxonomy_migrate.py` (databases, clip folders, lists) and by
`scripts/utils/models.py` (the names of the V3.0 preview at the model's output).

- `names`: old name -> `to` (the AviList name) and `kind` (`rename`, `lump`, `split` with its `parts`).
- `owner`: names decided by the owner (old name -> AviList name); kept when the table is made again.
- `undecided`: names with no single AviList match; the station leaves them as they are until the owner decides them.

Made by `tools/avilist_table.py` from the BirdNET+ Taxonomy v0.5-Nov2026 (birdnet-team, licence CC BY-SA 4.0,
AviList v2026) and the eBird/Clements 2024 species codes; this table is a derived work under the same licence
(CC BY-SA 4.0).
