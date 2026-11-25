CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('student', 'admin')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    author TEXT NOT NULL CHECK (length(trim(author)) > 0),
    isbn TEXT NOT NULL CHECK (length(trim(isbn)) > 0),
    normalized_isbn TEXT NOT NULL UNIQUE,
    search_title TEXT NOT NULL,
    search_author TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_books_search_title_id
    ON books (search_title, id);

CREATE INDEX IF NOT EXISTS idx_books_search_author
    ON books (search_author);

CREATE TABLE IF NOT EXISTS copies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE RESTRICT,
    barcode TEXT NOT NULL UNIQUE CHECK (
        length(trim(
            barcode,
            char(9) || char(10) || char(11) || char(12) || char(13) || char(32)
        )) > 0
    ),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_copies_book_barcode_id
    ON copies (book_id, barcode COLLATE NOCASE, id);

CREATE TABLE IF NOT EXISTS loans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    copy_id INTEGER NOT NULL REFERENCES copies(id) ON DELETE RESTRICT,
    borrowed_at TEXT NOT NULL,
    due_at TEXT NOT NULL,
    returned_at TEXT,
    CHECK (due_at > borrowed_at),
    CHECK (returned_at IS NULL OR returned_at >= borrowed_at)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_loans_active_copy
    ON loans (copy_id)
    WHERE returned_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_loans_user_borrowed
    ON loans (user_id, borrowed_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_loans_user_active
    ON loans (user_id, copy_id)
    WHERE returned_at IS NULL;

CREATE TABLE IF NOT EXISTS reservations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE RESTRICT,
    status TEXT NOT NULL CHECK (
        status IN ('queued', 'held', 'completed', 'cancelled', 'expired')
    ),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_reservations_active_user_book
    ON reservations (user_id, book_id)
    WHERE status IN ('queued', 'held');

CREATE INDEX IF NOT EXISTS idx_reservations_book_queue
    ON reservations (book_id, status, created_at, id);

CREATE TABLE IF NOT EXISTS reservation_holds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reservation_id INTEGER NOT NULL REFERENCES reservations(id) ON DELETE RESTRICT,
    copy_id INTEGER NOT NULL REFERENCES copies(id) ON DELETE RESTRICT,
    held_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    released_at TEXT,
    CHECK (expires_at > held_at),
    CHECK (released_at IS NULL OR released_at >= held_at)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_reservation_holds_active_copy
    ON reservation_holds (copy_id)
    WHERE released_at IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_reservation_holds_active_reservation
    ON reservation_holds (reservation_id)
    WHERE released_at IS NULL;
