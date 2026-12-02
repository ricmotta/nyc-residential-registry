# NYC Residential Registry

A registry of residential buildings in one New York City neighborhood, assembled from public sources. Every value keeps its origin, and missing data is shown, not hidden.

## Language

### Collection

**Source**:
One specific dataset or website we collect from, such as PLUTO or a single building's website. The agency or company behind it is its Publisher; two datasets from the same Publisher are two Sources.
_Avoid_: Provider, feed, agency

**Publisher**:
The agency or company that publishes a Source.
_Avoid_: Owner, vendor

**Terms Status**:
Whether the owner has cleared a Source for automated use under its terms: `approved` (the owner read the terms and allowed it), `pending` (not checked yet) or `blocked` (the terms forbid automated use). Only the owner sets `approved`.
_Avoid_: License, permission

**Fetch**:
One attempt to collect one item from a Source at a point in time. A Fetch is recorded even when the content is identical to the previous one, so it proves the data was still current on that date.
_Avoid_: Download, pull, scrape

**Source Registry**:
The versioned list of every Source the pipeline knows (`src/nyc_registry/sources.toml`): its Publisher, Terms Status, collection ladder step with the reason no lower step works, and refresh cadence. The pipeline refuses to collect a Source the registry does not list as `approved`.
_Avoid_: Source config, source list

**Pipeline Run**:
One execution of the pipeline. It records one row per Source in `pipeline_runs`: when it started and ended, how many Fetches it made, how many had new or unchanged content, its status and its error.
_Avoid_: Job, execution, batch

### NYC data

**BBL (Borough, Block, Lot)**:
The city's ten-digit ID for a Tax Lot: one digit for the borough, five for the block, four for the lot. In a condominium, the whole building has a billing BBL and each condo Unit has its own unit BBL.

**BIN (Building Identification Number)**:
The city's seven-digit ID for a single building. One Tax Lot can hold several BINs.

**BYTES of the Big Apple**:
DCP's download page for its datasets, such as PLUTO, MapPLUTO and PAD.

**DCP (Department of City Planning)**:
The city agency that publishes PLUTO, PAD and the NTAs.

**DOB (Department of Buildings)**:
The city agency that issues building permits; its job filings tell us when a building changed.

**DOF (Department of Finance)**:
The city agency that assesses property taxes and keeps the tax lot and condo records.

**Geosupport, Geoclient**:
DCP's tools that turn an address into its BBL, BIN and location; Geoclient is the web API version.

**HPD (Department of Housing Preservation and Development)**:
The city agency for housing; it publishes data on residential buildings and their registrations.

**LPC (Landmarks Preservation Commission)**:
The city agency that designates landmark buildings and historic districts.

**MapPLUTO**:
PLUTO plus the shape of each Tax Lot on the map.

**NTA (Neighborhood Tabulation Area)**:
An official set of neighborhood-sized areas drawn by DCP for statistics. We use the 2020 version to define our scope: MN0701, MN0702 and MN0703 (Upper West Side) and QN0201 (Long Island City) (ADR 0009).

**NYC Open Data**:
The city's public data portal. It runs on Socrata, which gives each dataset an ID such as `9nt8-h7nd` (the 2020 NTAs) and an API to download it.

**OTI (Office of Technology and Innovation)**:
The city's technology agency (formerly DoITT); it publishes the Building Footprints dataset.

**PAD (Property Address Directory)**:
DCP's dataset of address ranges for each street segment and the BBL and BIN they belong to. We use it to match an address to a Building.

**PLUTO (Primary Land Use Tax Lot Output)**:
DCP's dataset with one row per Tax Lot: floors, units, year built, area, land use and more.

### Maps

**Footprint**:
The outline of a building as seen from above, drawn as a polygon on a map. The city's Building Footprints dataset has one per BIN.

**Geometry**:
A shape stored in the database: a point, a line or a polygon.

**GeoJSON**:
A text format for geometries and their attributes, used by the Socrata API, for example for the NTA polygons.

**PostGIS**:
An add-on (extension) for the PostgreSQL database that lets it store and query geometries, for example "which NTA contains this point?".

**SRID (Spatial Reference ID)**:
The number that says which coordinate system a geometry uses. SRID 4326 is plain latitude and longitude, as in GPS. Geometries with different SRIDs must be converted before they can be compared.

### Property

**Tax Lot**:
A parcel of land as recorded by the city for taxes, identified by its BBL (borough, block, lot). A Tax Lot can hold several Buildings; in a condominium, each condo Unit also has its own unit BBL.
_Avoid_: Parcel, property, lot (alone)

**Building**:
A single physical structure, identified by the city's BIN when one exists. A Building sits on a Tax Lot; it is not the same thing as the Tax Lot.
_Avoid_: Property, address, lot

**Unit**:
One dwelling inside a Building, such as apartment 4B. Unit numbers are normalized so "Apt 4B", "#4B" and "4-B" name the same Unit.
_Avoid_: Apartment, residence, home

**Floor Plan**:
A drawing of a dwelling's layout, as published by a Source. It always belongs to a Building and may apply to zero, one or many Units, for example every Unit in line "A".
_Avoid_: Layout, blueprint, plan (alone)

**Photo**:
An image of a Building or its spaces, as published by a Source. It always belongs to a Building and may apply to zero, one or many Units, only when that link is certain.
_Avoid_: Picture, image (alone)

### Matching

**Spine**:
The Buildings and Tax Lots known from official city Sources, which every other Source is matched against. A record that matches nothing on the Spine goes to the Review Queue; it never creates a new Building on its own.
_Avoid_: Master list, golden list, backbone

**Review Queue**:
The single list of everything waiting for an Owner Decision: uncertain matches, records that matched nothing on the Spine, and conflicts between Claims. Each item shows its reason and the evidence side by side.
_Avoid_: Inbox, backlog, triage

### Claims

**Claim**:
One value for one field of one entity, as stated by one Source. For example, "PLUTO says this Building has 6 floors" is a Claim; "the building's website says 7" is another Claim about the same field. Later Fetches that repeat the same value confirm the existing Claim; a different value makes a new Claim.
_Avoid_: Fact, record, truth

**Confidence**:
How much a final value can be trusted, in three levels: `high` (set by an Owner Decision, or two independent Sources agree), `medium` (one Source, nobody disagrees) and `low` (Sources disagree beyond the field's tolerance, or the value comes only from a lower-ranked Source).
_Avoid_: Score, certainty, quality

**Lineage Group**:
A set of Sources that may copy data from one another, so their agreement does not count as independent confirmation. By default, each Publisher is one Lineage Group; a Source can belong to a different group for a specific field.
_Avoid_: Family, cluster

**Gap**:
A field with no usable Claim, always labeled with its reason: no known Source has the data; a Source has it but its terms (or its stated wishes, such as `robots.txt`) forbid our use; a Source has it but access needs an authorization we do not have, such as the building owner's; or a permitted Source has it but we have not collected it yet.
_Avoid_: Missing value, null, hole

### Quality

**Quarantine**:
Where data that failed validation waits, with the reason, and never reaches Gold. It is resolved only by fixing our code or by the Source correcting its data, never by editing it by hand; meanwhile the field uses the next-ranked Source, becomes a Gap, or takes an Owner Decision.
_Avoid_: Error table, dead letter, rejects

**Stale**:
A value that may be out of date, because no recent Fetch has confirmed it or because a newer building permit filing affects it.
_Avoid_: Old, expired, outdated

### Governance

**Owner Decision**:
A choice made by the project owner rather than taken from any Source, such as a manual override, a hand-labeled match pair or a source ranking. Owner Decisions are versioned in the repository, never edited only in the database.
_Avoid_: Manual entry, admin edit

### Delivery

**Holdout Scenario**:
An expected value about the registry, confirmed by the owner and hidden from whoever writes the code, such as "this Tax Lot has 6 floors" or "this address belongs to this Building".
_Avoid_: Acceptance test, golden record, fixture

**Holdout Report**:
The short result of running the Holdout Scenarios against a change: how many passed, and which scenario and field failed, without revealing the expected values.
_Avoid_: Satisfaction report, test report
