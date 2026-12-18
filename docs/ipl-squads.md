# IPL franchise squad data

The importer supports all 166 known franchise-seasons from each franchise's inaugural year through 2026. **The repository does not include complete, source-backed rosters for those 166 seasons.** Do not treat the number of imported players as proof of full squad coverage; unplayed bench members, mid-season replacements, and other roster changes need independent verification before a season can be marked complete.

An audited public auction-data source inventory describes its data as unverified, identifies a missing 2024 auction source, and flags 2025 sales missing from its tables. It does not establish final squads, unplayed members, all replacements, or season participation. Local match data can substantiate some match lineups, but not unplayed bench members or acquisition history. No rows from these incomplete sources have been represented as complete historical squads.

## Tables and identity

The SQLite DDL is in [ipl_squads_schema.sql](./ipl_squads_schema.sql). `franchise_season_squads` uses a unique `(player_id, franchise_id, season)` key for season-specific roster data and jersey media. `match_participations` records stable source `match_id`, season, franchise, player, and `played_flag`. A player's season-level played state is set from any matching true participation when participation records are imported.

Player imports resolve existing canonical `Player.name`, Cricsheet `Player.short_name`, aliases in `data/player_names.csv`, and persisted `player_name_aliases`. If a name matches multiple existing player records, the import fails rather than creating or silently choosing a duplicate. The CSV's franchise code is validated against that franchise and season (for example DD in 2018 and DC in 2019).

## CSV contract

Use the blank [squad template](../frontend/public/templates/ipl_squad_template.csv), whose exact columns and order are:

```csv
franchise_name,franchise_code,season,player_name,role,acquisition_type,price_inr,played_in_season,photo_source_type,jersey_photo_url,jersey_primary_hex,jersey_secondary_hex,roster_verification_status
```

`acquisition_type` accepts `Auction`, `Retained`, `Traded`, or `Replacement`. Price is INR, not crores; leave it blank if unknown. `played_in_season` must be a true/false value. Use `verified`, `partially_verified`, or `unverified` for the row's roster verification state. The accepted photo types are:

- `verified_season_jersey`: a manually checked player image in that franchise's jersey for the specified season.
- `verified_franchise_era_jersey`: a manually checked image in that franchise's jersey for the specified era, when an exact season image is unavailable.
- `fallback_jersey_avatar`: no image URL; the page renders a franchise-colored jersey silhouette with initials and role.

Verified image URLs must be HTTPS. The importer does not fetch or visually verify remote images, and the exact 13-column contract has no evidence/source URL field. Only set a verified photo type after a person confirms the player, franchise kit, and season/era; otherwise use the fallback. The supplied hex colors are used for the fallback avatar and are not claims of historically verified kit colors. Photos are never borrowed from another franchise or replaced with unrelated portraits.

The [participation template](../frontend/public/templates/ipl_match_participation_template.csv) has columns `match_id,season,franchise_name,player_name,played_flag`. Import participation records alongside or after the corresponding squad rows. When both are imported together, a squad `played_in_season` value must agree with the participation records.

## Upload and query

Upload at `/upload` or post one or both CSVs to `POST /import/ipl-squads`:

```powershell
curl.exe -X POST http://localhost:8000/import/ipl-squads `
  -F "squad_file=@squad.csv" `
  -F "participation_file=@participation.csv"
```

The **Full Auction Squad / Played Only** control on `/squads` filters the same imported roster by `played_in_season`. The API is paginated:

```text
GET /squads?season=2024&franchise_name=Sunrisers%20Hyderabad&played_only=false
GET /squads?season=2024&franchise_name=Sunrisers%20Hyderabad&played_only=true
```

After uploading a franchise-season batch, verify its imported rows and participation state in SQLite:

```sql
SELECT t.name AS franchise_name,
       s.season,
       COUNT(*) AS squad_members,
       SUM(CASE WHEN s.played_in_season THEN 1 ELSE 0 END) AS played_members,
       SUM(CASE WHEN s.roster_verification_status = 'verified' THEN 1 ELSE 0 END) AS verified_rows,
       SUM(CASE WHEN s.photo_source_type = 'fallback_jersey_avatar' THEN 1 ELSE 0 END) AS fallback_photos
FROM franchise_season_squads AS s
JOIN teams AS t ON t.id = s.franchise_id
WHERE t.name = :franchise_name AND s.season = :season
GROUP BY t.name, s.season;
```

Check that every season-level played flag agrees with its match records:

```sql
SELECT t.name AS franchise_name, s.season, p.name AS player_name,
       s.played_in_season,
       EXISTS (
           SELECT 1
           FROM match_participations AS mp
           WHERE mp.franchise_id = s.franchise_id
             AND mp.season = s.season
             AND mp.player_id = s.player_id
             AND mp.played_flag = 1
       ) AS has_played_record
FROM franchise_season_squads AS s
JOIN teams AS t ON t.id = s.franchise_id
JOIN players AS p ON p.id = s.player_id
WHERE t.name = :franchise_name AND s.season = :season
  AND s.played_in_season <> EXISTS (
       SELECT 1
       FROM match_participations AS mp
       WHERE mp.franchise_id = s.franchise_id
         AND mp.season = s.season
         AND mp.player_id = s.player_id
         AND mp.played_flag = 1
  );
```

The second query should return no rows when the participation table is complete for that batch. An empty result alone does not establish that the roster includes every bench player or replacement. `/squads/coverage` lists expected franchise-seasons and deliberately does not infer completeness from row counts.
