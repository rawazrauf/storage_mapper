# Storage Mapper
 
OSM storage tank content tagging tool for Iraq...
 
https://rawazrauf.github.io/storage_mapper

## Missing-tank candidates

`iraq_missing_tanks_pilot.ipynb` finds tanks in imagery that are not on OSM and exports `iq_missing_tanks.geojson`.
Commit that file next to `index.html` and the tool loads it automatically (other countries: `<iso2>_missing_tanks.geojson`),
or load it on your device from the menu with **Load file…**. Each candidate has to be confirmed by a person before it can be submitted.

## Data download

Iraq's storage tanks are backed up from OSM every month. See [`data/`](data/) for GeoJSON and FlatGeobuf files that open in QGIS.
