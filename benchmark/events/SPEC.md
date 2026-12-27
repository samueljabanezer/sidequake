# Events API

- `GET /events` lists events: `id`, `name`, `seats`, `free`.
- `POST /bookings` with `event_id`, `email`, `seats` (1 to 4) books seats. Answer 201 with `code`,
  `event_id`, `email` (as typed, without spaces around it), `seats`, `status` (`confirmed`), `booked_at`.
  Unknown event: 404. Seats outside 1 to 4: 400. Not enough free seats: 409.
  One person can have one confirmed booking per event; a second gives 409. Emails are the same person
  if they differ only in capitals or in spaces around them. After cancelling, they can book again.
- `DELETE /bookings/<code>` cancels: gives the booking with `status` `cancelled`, and the seats are free
  again. Unknown code: 404. Already cancelled: 409, and nothing changes.
- `GET /bookings?email=` lists all bookings of a person, cancelled ones too, oldest first.
- `GET /events/<id>/attendees` lists `email` and `seats` of confirmed bookings, sorted by email.
  Unknown event: 404.
