-- Runs once, when the local database volume is first created.
-- A separate database for integration tests, so tests never touch dev data.
CREATE DATABASE mufta_test;
-- A separate database for the Playwright journeys (frontend/e2e/journeys/).
CREATE DATABASE mufta_e2e;
