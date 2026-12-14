CREATE TABLE IF NOT EXISTS journey_site (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL, modern_label TEXT NOT NULL,
    longitude DOUBLE PRECISION NOT NULL CHECK(longitude BETWEEN -180 AND 180),
    latitude DOUBLE PRECISION NOT NULL CHECK(latitude BETWEEN -90 AND 90),
    location_note TEXT NOT NULL, source_url TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS journey_stop (
    person_id TEXT NOT NULL REFERENCES person(id),
    sequence INTEGER NOT NULL CHECK(sequence>0),
    site_id TEXT NOT NULL REFERENCES journey_site(id),
    event_id TEXT REFERENCES event(id),
    work_id TEXT REFERENCES work_life_context(work_id),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','reviewing','published','withdrawn')),
    PRIMARY KEY(person_id,sequence),
    CHECK((event_id IS NULL) <> (work_id IS NULL))
);
