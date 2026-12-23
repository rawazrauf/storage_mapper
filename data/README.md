# Storage tank data

Every `man_made=storage_tank` in Iraq on OpenStreetMap, backed up on the 1st of each month.
To run a backup now: **Actions → Back up storage tanks → Run workflow**.

| File | Use |
| --- | --- |
| `iq_storage_tanks.geojson` | Latest data for QGIS and most GIS tools |
| `iq_storage_tanks.fgb` | Same data as FlatGeobuf, a cloud-friendly vector format |
| `iq_changes.md` | What changed since the previous backup |
| `backups/iq_<date>.json.gz` | Full dated snapshots: all tags, node ids and versions |

**QGIS:** Layer → Add Layer → Add Vector Layer → Protocol: HTTP(S), then paste

    https://raw.githubusercontent.com/rawazrauf/storage_mapper/main/data/iq_storage_tanks.geojson

`all_tags` holds each tank's complete tags. `diameter_m` is calculated from the outline.

**After vandalism:** `iq_changes.md` links to the history of each affected tank. Revert the bad changeset
on OSM where possible; use the snapshots to see what the tags and shapes were before.

Data © OpenStreetMap contributors, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Credit OpenStreetMap when you use it.
