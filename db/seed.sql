-- CRSS - Të dhëna demonstrative fillestare (PostgreSQL)
-- Rolet dhe lejet zyrtare sipas TOR v1.0 dhe fjalorit të përbashkët (pa të dhëna reale të FIEK-ut).
-- Llogaritë demonstrative dhe tiketat fiktive ngarkohen automatikisht nga backend/app/seed.py
-- me hash scrypt të kripëzuar (NFR-05).

INSERT INTO roles (code, name, description) VALUES
    ('REPORTER',   'Raportues',              'Student ose profesor që raportojnë probleme dhe përcjellin tiketat e veta.'),
    ('STAFF',      'Administratë',           'Shqyrton raportimet, korrigjon kategorinë/prioritetin, cakton dhe sheh statistikat.'),
    ('TECHNICIAN', 'Personel teknik',        'Trajton dhe zgjidh vetëm tiketat që i janë caktuar aktualisht.'),
    ('ADMIN',      'Administrator platforme','Menaxhon llogaritë, rolet, kategoritë dhe regjistrin e auditimit.')
ON CONFLICT (code) DO NOTHING;

INSERT INTO permissions (code, description) VALUES
    ('TICKET_CREATE',      'Krijimi i tiketave të reja (FR-05–FR-08)'),
    ('TICKET_VIEW_OWN',    'Shikimi i tiketave personale (FR-10–FR-12)'),
    ('TICKET_REVIEW',      'Shqyrtimi, kategorizimi, prioriteti dhe caktimi/ricaktimi (FR-13–FR-16)'),
    ('TICKET_TREAT',       'Trajtimi, përditësimi dhe zgjidhja e tiketave të caktuara (FR-17–FR-21)'),
    ('STATS_VIEW',         'Shikimi i përmbledhjeve statistikore (FR-35–FR-36)'),
    ('USER_MANAGE',        'Shikimi, përditësimi dhe aktivizimi/çaktivizimi i llogarive (FR-29–FR-30)'),
    ('ROLE_MANAGE',        'Caktimi dhe ndryshimi i roleve dhe lejeve (FR-31)'),
    ('CATEGORY_MANAGE',    'Krijimi, ndryshimi dhe çaktivizimi i kategorive (FR-32–FR-33)'),
    ('AUDIT_VIEW',         'Shikimi i regjistrit të pandryshueshëm të auditimit (FR-34)')
ON CONFLICT (code) DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r, permissions p
WHERE (r.code = 'REPORTER'   AND p.code IN ('TICKET_CREATE', 'TICKET_VIEW_OWN'))
   OR (r.code = 'STAFF'      AND p.code IN ('TICKET_REVIEW', 'STATS_VIEW'))
   OR (r.code = 'TECHNICIAN' AND p.code IN ('TICKET_TREAT'))
   OR (r.code = 'ADMIN'      AND p.code IN ('USER_MANAGE', 'ROLE_MANAGE', 'CATEGORY_MANAGE', 'AUDIT_VIEW'))
ON CONFLICT DO NOTHING;

INSERT INTO categories (name, description, is_active) VALUES
    ('Pajisje dhe laboratorë',   'Kompjuterë, projektorë, rrjet lokal dhe pajisje laboratorike në FIEK.', TRUE),
    ('Infrastrukturë dhe mirëmbajtje', 'Ndriçim, ngrohje, dyer, karrige dhe mirëmbajtje fizike e ambienteve.', TRUE),
    ('Mbështetje administrative','Kërkesa për dokumente, qasje në shërbime dhe mbështetje administrative.', TRUE),
    ('Siguri në kampus',         'Situata që lidhen me sigurinë fizike ose qasjen e autorizuar në objekt.', TRUE),
    ('Printim',                  'Kategori e çaktivizuar për testim të ruajtjes së historikut dhe statistikave.', FALSE)
ON CONFLICT (name) DO NOTHING;
