# Stay-Desk
A lightweight, fast hotel front-desk and property management system built with FastAPI, SQLAlchemy, and SQLite.
# StayDesk — Hotel Management System

StayDesk is a lightweight, web-based hotel front-desk and property management application built with **FastAPI**, **SQLAlchemy**, **SQLite**, and **Jinja2** templates[cite: 1, 4, 6]. It streamlines room inventory, guest records, reservations, check-ins/check-outs, incidental billing, and daily front-desk analytics[cite: 4, 5].

---

## Features

- **Front-Desk Dashboard:** Real-time overview of room availability (Available, Occupied, Maintenance), occupancy percentage, today's expected arrivals, due departures, and current month's revenue.
- **Room & Category Management:** Define room types (e.g., Standard, Single, Double, Deluxe, Suite) with custom nightly rates (formatted in INR `₹`) and capacities, manage individual rooms, and toggle maintenance status[cite: 3, 4, 5].
- **Guest Directory:** Store and search guest profiles by name or phone number, including email, ID proof, and address details[cite: 4, 5].
- **Reservation Engine:** Search available rooms by check-in/check-out dates and room type with built-in overlap protection and rate locking at the time of booking[cite: 4, 5].
- **Stay Lifecycle & Billing:**
  - Check guests in (`booked` → `checked_in`) and automatically mark rooms as `occupied`[cite: 4].
  - Add incidental charges (e.g., room service, minibar) during an active stay[cite: 4].
  - Check guests out (`checked_in` → `checked_out`), calculate grand totals, free up the room, and generate itemized printable invoices[cite: 4].
  - Cancel unfulfilled reservations[cite: 4].
- **Stats API:** JSON endpoint (`/api/stats`) exposing live property metrics[cite: 4].

---

## Tech Stack

- **Backend:** FastAPI, Uvicorn, Pydantic[cite: 4, 6]
- **Database & ORM:** SQLAlchemy, SQLite (`hotels.db` with foreign key enforcement enabled)[cite: 1]
- **Templating:** Jinja2 (Server-Side Rendered HTML)[cite: 4, 6]

---

## Project Structure

```text
staydesk/
├── main.py            # FastAPI application, validation schemas, business logic & routes
├── database.py        # SQLAlchemy engine, session factory, and SQLite PRAGMA setup
├── models.py          # ORM models (RoomType, Room, Guest, Booking, Charge)
├── dependencies.py    # FastAPI database session dependency (`get_db`)
├── requirements.txt   # Python dependencies
├── hotels.db          # SQLite database (auto-created on startup)
└── templates/         # Jinja2 HTML templates (dashboard, rooms, guests, book, bookings, invoice, error)
