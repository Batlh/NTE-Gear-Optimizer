# Data sources

Revision 0 · 2026-11-26 · Research input, not an independent verification.

Numeric observations and original project-authored qualifiers; no guide prose or artwork.
The source tables retain SourceID, timestamp, evidence class and source patch.
Blank TSV fields map to JSON null, not zero.
All 33 input members were verified against the approved SHA-256 manifest.
R15-03 and R15-04 are explicit user decisions, stored separately from observations.
R15-02: legacy 1.4 guide targets are NOT_VERIFIED_FOR_1_5; this package does not
claim that absent legacy targets have been rechecked. Below-Lv80 Ark curve is unknown.

- QQ_MASTER: https://docs.qq.com/sheet/DUEVxck1xTFpoZ0ZU?tab=000001 (retrieved 2026-11-25T21:36:02.127Z; COMMUNITY_DIRECT_BROWSER; patch UNVERIFIED)
- QQ_COMPONENTS: https://docs.qq.com/sheet/DUEVxck1xTFpoZ0ZU?tab=000004 (retrieved 2026-11-25T21:36:02.127Z; COMMUNITY_DIRECT_BROWSER; patch UNVERIFIED)
- NGA_666BJ: https://bbs.nga.cn/read.php?tid=46659382 (retrieved 2026-11-25T21:36:02.127Z; COMMUNITY_DIRECT_BROWSER; patch UNVERIFIED)
- OFFICIAL_15: https://nte.perfectworld.com/de/article/news/gamenews/20261109/264947.html (retrieved 2026-11-25T21:34:14.655Z; OFFICIAL_PATCH_NOTES; patch 1.5)
- OFFICIAL_INDEX: https://nte.perfectworld.com/de/article/news/gamenews/index.html (retrieved 2026-11-25T21:40:20.655Z; OFFICIAL_NEWS_INDEX; patch 1.5)
- NV_ELYMS: https://neverness.app/characters/elyms (retrieved 2026-11-25T21:37:50.705Z; COMMUNITY_DATABASE; patch 1.5_CLAIMED)
- NV_CHARACTERS: https://neverness.app/characters (retrieved 2026-11-25T21:36:23.144Z; COMMUNITY_DATABASE; patch 1.5_CLAIMED)
- NV_ECHO: https://neverness.app/arcs/echoes-on-hold (retrieved 2026-11-25T21:38:42.541Z; COMMUNITY_DIRECT_BROWSER; patch 1.5_CLAIMED)
- NV_DOTTED: https://neverness.app/arcs/dotted-horizon (retrieved 2026-11-25T21:38:52.277Z; COMMUNITY_DIRECT_BROWSER; patch 1.5_CLAIMED)
- NV_SETS: https://neverness.app/console/lost-radiance (retrieved 2026-11-25T22:16:45.354Z; COMMUNITY_DATABASE; patch 1.5_CLAIMED)
- PW_ARCS: https://www.prydwen.gg/neverness-to-everness/arcs (retrieved 2026-11-25T21:39:15.885Z; COMMUNITY_GUIDE_DATA; patch UNVERIFIED)
- PW_MODULES: https://www.prydwen.gg/neverness-to-everness/guides/modules-stats (retrieved 2026-11-25T21:40:42.954Z; COMMUNITY_GUIDE_DATA; patch UNVERIFIED)
- PW_ELYMS: https://www.prydwen.gg/neverness-to-everness/characters/elyms (retrieved 2026-11-25T21:36:23.144Z; COMMUNITY_GUIDE_DATA; patch 1.5)
- PW_EXE: https://www.prydwen.gg/neverness-to-everness/characters/exe (retrieved 2026-11-25T21:36:23.144Z; COMMUNITY_GUIDE_DATA; patch UNVERIFIED)
- PW_SHINKU: https://www.prydwen.gg/neverness-to-everness/characters/shinku (retrieved 2026-11-25T21:36:23.144Z; COMMUNITY_GUIDE_DATA; patch 1.2)
- PW_LINKO: https://www.prydwen.gg/neverness-to-everness/characters/linko (retrieved 2026-11-25T21:38:10.616Z; COMMUNITY_GUIDE_DATA; patch 1.3)
- PW_AKANE: https://www.prydwen.gg/neverness-to-everness/characters/akane-rin (retrieved 2026-11-25T21:38:10.616Z; COMMUNITY_GUIDE_DATA; patch 1.4)
- PW_ZERO: https://www.prydwen.gg/neverness-to-everness/characters/zero (retrieved 2026-11-25T21:38:10.616Z; COMMUNITY_GUIDE_DATA; patch 1)
- BASE_N5D: research/N5D/NTE_v028_RECONCILED_R4_ERRATUM_4_REV_5_N5D_REV_1.zip (retrieved 2026-11-25T22:12:27.774Z; FROZEN_RESEARCH_BASELINE; patch 1.4_TARGET)
- BASE_XLSX: builder/v028_n5c/NTE_Gear_Optimizer_v0.28.xlsx (retrieved 2026-11-25T21:48:59.065752+00:00; FROZEN_PRODUCT_BASELINE; patch 1.4_TARGET)
- LOCAL_RESEARCH: LOCAL:AUFTRAG_RESEARCH_PATCH15_v029.md (retrieved 2026-11-25T22:17:12.638770+00:00; LOCAL_ANALYSIS; patch NOT_APPLICABLE)
- IV_ECHO: https://www.icy-veins.com/neverness-to-everness/weapons/echoes-on-hold (retrieved 2026-11-25T21:37:50.705Z; COMMUNITY_GUIDE_DATA; patch UNVERIFIED)

## Patch 1.6 (Phase 2D-3)

`patch_1_6_r1/source/MANIFEST.tsv` binds the accepted research delivery (59 files,
manifest SHA-256 F0DD7C8FEF3E1387790B34DD3BFF9C2CC8EA131CE5422EE73AC909262C044C92).
`tools/import_patch16.py` normalizes approved stat aliases before choosing the newest
observation per profile/stat. It produces 192 targets, 32 profiles, 27 characters;
the 74 performance branches remain historical 1.4 data, unverified for 1.6.
Guide target freshness does not verify their full bonus basis or those branches.
Missing values remain unknown; lower-level e8=Q# values are not interpolated.
The original 1.5 package and 1.4 reference dataset remain unchanged.


## Approved 1.6B supplement

The separately approved public supplement is in patch_1_6B_r1/source; provenance, timestamps, evidence classes and uncertainty remain in its tables. It adds supplied German and English names and two Arks, with usable values only at the supplied level 80. It does not authorize interpolation, new translations or use of the Puka/bond/mixing observations in calculations. The private Research changelog is not distributed. The original 1.5 package, original 1.6 source and historical 1.4 reference remain unchanged. See docs/DATENUPDATE.md for reproducible compilation and the public-manifest CI comparison. These data are not relicensed by the project MIT license.
