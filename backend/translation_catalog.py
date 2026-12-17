from database import connection

CATALOG = [
    ("KJV", "King James Version", "Traditional English Bible"),
    ("NKJV", "New King James Version", "Modernized King James English"),
    ("NIV", "New International Version", "Contemporary English translation"),
    ("RSV", "Revised Standard Version", "English Bible translation"),
    ("AMP", "Amplified Bible", "Expanded English translation"),
    ("NLT", "New Living Translation", "Contemporary English translation"),
    ("GNT", "Good News Translation", "Clear contemporary English"),
    ("MSG", "The Message", "Contemporary paraphrase"),
    ("ESV", "English Standard Version", "Essentially literal translation"),
    ("NASB", "New American Standard Bible", "Formal English translation"),
    ("CSB", "Christian Standard Bible", "Modern English translation"),
    ("HCSB", "Holman Christian Standard Bible", "Earlier CSB edition"),
    ("CEV", "Contemporary English Version", "Accessible English translation"),
    ("NET", "New English Translation", "Modern translation with notes"),
    ("NRSVUE", "New Revised Standard Version Updated Edition",
     "Updated English translation"),
]

def seed_catalog():
    with connection() as db:
        for code, name, description in CATALOG:
            db.execute("""
                INSERT INTO translation_catalog
                    (code, name, description, license_status)
                VALUES (?, ?, ?, 'pending')
                ON CONFLICT(code) DO UPDATE SET
                    name=excluded.name,
                    description=excluded.description
            """, (code, name, description))


def list_catalog():
    with connection() as db:
        rows = db.execute("""
            SELECT c.*,
                   CASE
                     WHEN COALESCE(t.installed, 0)=1
                      AND EXISTS (
                          SELECT 1 FROM verses v
                          WHERE v.translation=c.code
                      )
                     THEN 1 ELSE 0
                   END AS installed,
                   COALESCE((
                       SELECT COUNT(*) FROM verses v
                       WHERE v.translation=c.code
                   ), 0) AS verse_count,
                   COALESCE(d.status, 'not_installed') AS download_status
            FROM translation_catalog c
            LEFT JOIN translations t ON t.code=c.code
            LEFT JOIN translation_downloads d ON d.code=c.code
            WHERE c.catalog_enabled=1
            ORDER BY CASE WHEN c.code='KJV' THEN 0 ELSE 1 END,
                     c.name
        """).fetchall()

        return [dict(row) for row in rows]

def update_package(code, url, sha256, size, license_status):
    code = code.strip().upper()
    with connection() as db:
        result = db.execute("""
            UPDATE translation_catalog
            SET package_url=?,
                package_sha256=?,
                package_size=?,
                license_status=?,
                updated_at=CURRENT_TIMESTAMP
            WHERE code=?
        """, (url, sha256, int(size), license_status, code))
        return result.rowcount == 1
