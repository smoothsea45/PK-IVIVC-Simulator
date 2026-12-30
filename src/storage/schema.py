"""Version 1 storage schemas. No database is created on import."""
SCHEMA_VERSION = 1

LITERATURE = """
CREATE TABLE library_info (version TEXT PRIMARY KEY NOT NULL);
CREATE TABLE publications (
 publication_id TEXT PRIMARY KEY NOT NULL, citation TEXT NOT NULL, doi_or_url TEXT
);
CREATE TABLE sources (
 source_id TEXT PRIMARY KEY NOT NULL,
 publication_id TEXT NOT NULL REFERENCES publications,
 page TEXT, table_or_figure TEXT, panel TEXT, notes TEXT
);
CREATE TABLE studies (study_id TEXT PRIMARY KEY NOT NULL, metadata TEXT NOT NULL);
CREATE TABLE study_publications (
 study_id TEXT NOT NULL REFERENCES studies,
 publication_id TEXT NOT NULL REFERENCES publications,
 PRIMARY KEY(study_id, publication_id)
);
CREATE TABLE formulations (
 formulation_id TEXT PRIMARY KEY NOT NULL, identity TEXT NOT NULL,
 independence_group TEXT NOT NULL
);
CREATE TABLE batches (
 batch_id TEXT PRIMARY KEY NOT NULL,
 formulation_id TEXT NOT NULL REFERENCES formulations
);
CREATE TABLE profiles (
 profile_id TEXT PRIMARY KEY NOT NULL,
 study_id TEXT NOT NULL REFERENCES studies,
 formulation_id TEXT NOT NULL REFERENCES formulations,
 batch_id TEXT REFERENCES batches,
 kind TEXT NOT NULL CHECK(kind IN ('pk','dissolution')),
 metadata TEXT NOT NULL
);
CREATE TABLE profile_sources (
 profile_id TEXT NOT NULL REFERENCES profiles, source_id TEXT NOT NULL REFERENCES sources,
 PRIMARY KEY(profile_id, source_id)
);
CREATE TABLE observations (
 profile_id TEXT NOT NULL REFERENCES profiles,
 revision INTEGER NOT NULL CHECK(revision > 0),
 time_h REAL NOT NULL CHECK(time_h >= 0),
 row_json TEXT NOT NULL, original_value TEXT, original_unit TEXT,
 conversion TEXT, source_id TEXT REFERENCES sources, location TEXT,
 method TEXT NOT NULL CHECK(method IN ('reported','transcribed','digitized','calculated','estimated','predicted','synthetic')),
 uncertainty TEXT,
 PRIMARY KEY(profile_id, revision, time_h)
);
CREATE TABLE profile_links (
 pair_id TEXT PRIMARY KEY NOT NULL,
 pk_profile_id TEXT NOT NULL REFERENCES profiles,
 dissolution_profile_id TEXT NOT NULL REFERENCES profiles,
 match_level TEXT NOT NULL CHECK(match_level IN ('same_batch','same_formulation','unknown','conflict')),
 review_status TEXT NOT NULL, analysis_role TEXT,
 metadata TEXT NOT NULL
);
CREATE TABLE link_sources (
 pair_id TEXT NOT NULL REFERENCES profile_links, source_id TEXT NOT NULL REFERENCES sources,
 location TEXT NOT NULL, PRIMARY KEY(pair_id,source_id,location)
);
"""
WORKSPACE = """
CREATE TABLE project_revisions (
 project_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision > 0),
 snapshot TEXT NOT NULL, PRIMARY KEY(project_id, revision)
);
"""
