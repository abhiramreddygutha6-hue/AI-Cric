-- teams and players are existing AiCric tables.
CREATE TABLE IF NOT EXISTS player_name_aliases (
    id INTEGER PRIMARY KEY,
    alias_norm VARCHAR(120) NOT NULL,
    alias_name VARCHAR(120) NOT NULL,
    player_id INTEGER NOT NULL REFERENCES players(id)
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_player_name_aliases_alias_norm
    ON player_name_aliases(alias_norm);
CREATE INDEX IF NOT EXISTS ix_player_name_aliases_player_id
    ON player_name_aliases(player_id);

CREATE TABLE IF NOT EXISTS franchise_season_squads (
    id INTEGER PRIMARY KEY,
    franchise_id INTEGER NOT NULL REFERENCES teams(id),
    player_id INTEGER NOT NULL REFERENCES players(id),
    season INTEGER NOT NULL CHECK (season BETWEEN 2008 AND 2026),
    franchise_code VARCHAR(12) NOT NULL DEFAULT '',
    role VARCHAR(80) NOT NULL,
    acquisition_type VARCHAR(20) NOT NULL
        CHECK (acquisition_type IN ('Auction', 'Retained', 'Traded', 'Replacement')),
    price_inr NUMERIC(14, 2) CHECK (price_inr IS NULL OR price_inr >= 0),
    played_in_season BOOLEAN NOT NULL DEFAULT 0,
    jersey_photo_url VARCHAR(1000),
    photo_source_type VARCHAR(32) NOT NULL CHECK (
        photo_source_type IN (
            'verified_season_jersey',
            'verified_franchise_era_jersey',
            'fallback_jersey_avatar'
        )
    ),
    jersey_primary_hex VARCHAR(7) NOT NULL DEFAULT '#1F6B4A',
    jersey_secondary_hex VARCHAR(7) NOT NULL DEFAULT '#F1F3EE',
    roster_verification_status VARCHAR(24) NOT NULL DEFAULT 'unverified'
        CHECK (roster_verification_status IN ('verified', 'partially_verified', 'unverified')),
    photo_source_url VARCHAR(1000),
    roster_source_url VARCHAR(1000),
    UNIQUE (franchise_id, season, player_id)
);

CREATE INDEX IF NOT EXISTS ix_franchise_season_squads_franchise_id
    ON franchise_season_squads(franchise_id);
CREATE INDEX IF NOT EXISTS ix_franchise_season_squads_player_id
    ON franchise_season_squads(player_id);
CREATE INDEX IF NOT EXISTS ix_franchise_season_squads_season
    ON franchise_season_squads(season);

CREATE TABLE IF NOT EXISTS match_participations (
    id INTEGER PRIMARY KEY,
    match_id VARCHAR(100) NOT NULL,
    season INTEGER NOT NULL CHECK (season BETWEEN 2008 AND 2026),
    franchise_id INTEGER NOT NULL REFERENCES teams(id),
    player_id INTEGER NOT NULL REFERENCES players(id),
    played_flag BOOLEAN NOT NULL,
    UNIQUE (match_id, franchise_id, player_id)
);

CREATE INDEX IF NOT EXISTS ix_match_participations_match_id
    ON match_participations(match_id);
CREATE INDEX IF NOT EXISTS ix_match_participations_franchise_id
    ON match_participations(franchise_id);
CREATE INDEX IF NOT EXISTS ix_match_participations_player_id
    ON match_participations(player_id);
CREATE INDEX IF NOT EXISTS ix_match_participations_season
    ON match_participations(season);
