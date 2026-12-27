# Library API

- `GET /books` lists all books: `id`, `title`, `author` (null if unknown), `free` (copies left).
  `?author=` keeps books whose author contains that text, ignoring capitals. Books without an author
  never match an author search, but they are in the full list, with `author` null.
- `POST /loans` with `member`, `book_id`, `date` lends one copy for 14 days. Answer 201 with `id`,
  `member`, `book_id`, `due`, `returned` (null), `fine` (0), `created_at`.
  Unknown book: 404. No copies left: 409. A member can have at most 3 books at once; a fourth gives 403.
  Returned books do not count.
- `POST /loans/<id>/return` with `date` ends the loan and gives it back with `returned` and `fine`.
  The fine is 5 for each day after the due date. On the due date or earlier it is 0.
  Unknown loan: 404. Already returned: 409, and nothing changes.
- `GET /members/<name>/loans` lists all loans of a member, returned ones too, oldest first.
- `GET /members/<name>/fines` gives `total`, the sum of all fines of the member.
