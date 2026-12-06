
from datetime import date

from fastapi import FastAPI, Request, Depends, Form, status
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from database import Base, engine
from models import RoomType, Room, Guest, Booking, Charge
from dependencies import get_db

Base.metadata.create_all(bind=engine)

app = FastAPI(title="StayDesk")

templates = Jinja2Templates(directory="templates")
templates.env.filters["inr"] = lambda v: f"₹{(v or 0):,.0f}"
templates.env.filters["dmy"] = lambda d: d.strftime("%d %b %Y") if d else ""

ACTIVE = ("booked", "checked_in")


class GuestIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=10, max_length=15)
    email: str = Field(default="", max_length=100)
    id_proof: str = Field(default="", max_length=100)
    address: str = Field(default="", max_length=300)


class RoomTypeIn(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    price_per_night: float = Field(gt=0)
    capacity: int = Field(ge=1, le=10)


class ChargeIn(BaseModel):
    description: str = Field(min_length=2, max_length=100)
    amount: float = Field(gt=0)



def redirect(url: str):
    return RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)


def error_page(req: Request, message: str, back: str = "/", code: int = 400):
    return templates.TemplateResponse(
        request=req,
        name="error.html",
        context={"message": message, "back": back},
        status_code=code,
    )


def first_error(e: ValidationError):
    err = e.errors()[0]
    field = str(err["loc"][0]) if err.get("loc") else "input"
    return f"{field}: {err['msg']}"


def parse_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def check_stay_dates(ci, co):
    """Return an error message, or None if the dates are fine."""
    if not ci or not co:
        return "Enter both a check-in and a check-out date."
    if ci < date.today():
        return "Check-in can't be in the past."
    if co <= ci:
        return "Check-out must be after check-in."
    return None


def nights(check_in, check_out):
    return max(1, (check_out - check_in).days)


def overlapping(check_in, check_out):
    # Two stays overlap when: new_in < old_out AND new_out > old_in
    return (
        Booking.status.in_(ACTIVE),
        Booking.check_in < check_out,
        Booking.check_out > check_in,
    )


def available_rooms(db: Session, check_in, check_out, type_id=None):
    busy = select(Booking.room_id).where(*overlapping(check_in, check_out))
    q = db.query(Room).filter(Room.status != "maintenance", ~Room.id.in_(busy))
    if type_id:
        q = q.filter(Room.room_type_id == type_id)
    return q.order_by(Room.room_number).all()


def is_room_free(db: Session, room_id, check_in, check_out):
    clash = (
        db.query(Booking.id)
        .filter(Booking.room_id == room_id, *overlapping(check_in, check_out))
        .first()
    )
    return clash is None


def bill(booking):
    n = nights(booking.check_in, booking.check_out)
    room_total = n * booking.rate_per_night
    extras_total = sum(c.amount for c in booking.charges)
    return {
        "nights": n,
        "rate": booking.rate_per_night,
        "room_total": room_total,
        "extras": booking.charges,
        "extras_total": extras_total,
        "grand_total": room_total + extras_total,
    }



@app.get("/")
def dashboard(req: Request, db: Session = Depends(get_db)):
    today = date.today()
    rooms = db.query(Room).order_by(Room.room_number).all()
    counts = {s: sum(1 for r in rooms if r.status == s) for s in ("available", "occupied", "maintenance")}
    usable = len(rooms) - counts["maintenance"]
    occupancy = round(counts["occupied"] * 100 / usable) if usable else 0

    arrivals = db.query(Booking).filter(Booking.status == "booked", Booking.check_in == today).all()
    departures = db.query(Booking).filter(Booking.status == "checked_in", Booking.check_out <= today).all()
    revenue = (
        db.query(func.coalesce(func.sum(Booking.total_amount), 0))
        .filter(Booking.status == "checked_out", Booking.check_out >= today.replace(day=1))
        .scalar()
    )
    return templates.TemplateResponse(
        request=req,
        name="dashboard.html",
        context={
            "today": today, "rooms": rooms, "counts": counts, "occupancy": occupancy,
            "arrivals": arrivals, "departures": departures, "revenue": revenue,
        },
    )



@app.get("/rooms")
def rooms_page(req: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        request=req,
        name="rooms.html",
        context={
            "rooms": db.query(Room).order_by(Room.room_number).all(),
            "room_types": db.query(RoomType).order_by(RoomType.price_per_night).all(),
        },
    )


@app.post("/room-types/add")
def add_room_type(req: Request, name: str = Form(), price_per_night: float = Form(),
                  capacity: int = Form(), db: Session = Depends(get_db)):
    try:
        data = RoomTypeIn(name=name.strip(), price_per_night=price_per_night, capacity=capacity)
    except ValidationError as e:
        return error_page(req, first_error(e), "/rooms")
    if db.query(RoomType).filter(func.lower(RoomType.name) == data.name.lower()).first():
        return error_page(req, f"A room type called {data.name} already exists.", "/rooms")
    db.add(RoomType(name=data.name, price_per_night=data.price_per_night, capacity=data.capacity))
    db.commit()
    return redirect("/rooms")


@app.post("/rooms/add")
def add_room(req: Request, room_number: str = Form(), room_type_id: int = Form(),
             db: Session = Depends(get_db)):
    room_number = room_number.strip()
    if not room_number:
        return error_page(req, "Enter a room number.", "/rooms")
    if db.query(Room).filter(Room.room_number == room_number).first():
        return error_page(req, f"Room {room_number} already exists.", "/rooms")
    if not db.get(RoomType, room_type_id):
        return error_page(req, "Choose a room type. Add one first if the list is empty.", "/rooms")
    db.add(Room(room_number=room_number, room_type_id=room_type_id))
    db.commit()
    return redirect("/rooms")


@app.post("/rooms/{room_id}/maintenance")
def toggle_maintenance(req: Request, room_id: int, db: Session = Depends(get_db)):
    room = db.get(Room, room_id)
    if not room:
        return error_page(req, "Room not found.", "/rooms", 404)
    if room.status == "occupied":
        return error_page(req, f"Room {room.room_number} has a guest in it. Check them out first.", "/rooms")
    room.status = "available" if room.status == "maintenance" else "maintenance"
    db.commit()
    return redirect("/rooms")


@app.get("/guests")
def guests_page(req: Request, q: str = "", db: Session = Depends(get_db)):
    query = db.query(Guest)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(or_(Guest.name.ilike(like), Guest.phone.like(like)))
    return templates.TemplateResponse(
        request=req,
        name="guests.html",
        context={"guests": query.order_by(Guest.name).all(), "q": q},
    )


@app.post("/guests/add")
def add_guest(req: Request, name: str = Form(), phone: str = Form(), email: str = Form(""),
              id_proof: str = Form(""), address: str = Form(""), db: Session = Depends(get_db)):
    try:
        g = GuestIn(name=name.strip(), phone=phone.strip(), email=email.strip(),
                    id_proof=id_proof.strip(), address=address.strip())
    except ValidationError as e:
        return error_page(req, first_error(e), "/guests")
    db.add(Guest(name=g.name, phone=g.phone, email=g.email, id_proof=g.id_proof, address=g.address))
    db.commit()
    return redirect("/guests")



@app.get("/book")
def book_page(req: Request, check_in: str = "", check_out: str = "", type_id: str = "",
              db: Session = Depends(get_db)):
    ci, co = parse_date(check_in), parse_date(check_out)
    rooms, message, night_count = None, None, 0
    if check_in or check_out:
        message = check_stay_dates(ci, co)
        if not message:
            rooms = available_rooms(db, ci, co, int(type_id) if type_id.isdigit() else None)
            night_count = nights(ci, co)
    return templates.TemplateResponse(
        request=req,
        name="book.html",
        context={
            "room_types": db.query(RoomType).order_by(RoomType.price_per_night).all(),
            "guests": db.query(Guest).order_by(Guest.name).all(),
            "rooms": rooms, "message": message, "night_count": night_count,
            "check_in": check_in, "check_out": check_out, "type_id": type_id,
            "today": date.today(),
        },
    )


@app.post("/book/confirm")
def confirm_booking(req: Request, guest_id: int = Form(), room_id: int = Form(),
                    check_in: str = Form(), check_out: str = Form(), db: Session = Depends(get_db)):
    ci, co = parse_date(check_in), parse_date(check_out)
    problem = check_stay_dates(ci, co)
    if problem:
        return error_page(req, problem, "/book")
    guest, room = db.get(Guest, guest_id), db.get(Room, room_id)
    if not guest or not room:
        return error_page(req, "Choose a guest and a room.", "/book")
    if room.status == "maintenance":
        return error_page(req, f"Room {room.room_number} is under maintenance.", "/book")
    # Check again right before saving, in case someone booked it a moment ago
    if not is_room_free(db, room.id, ci, co):
        return error_page(req, f"Room {room.room_number} was just booked for those dates. Search again.", "/book")
    booking = Booking(guest_id=guest.id, room_id=room.id, check_in=ci, check_out=co,
                      rate_per_night=room.room_type.price_per_night)
    db.add(booking)
    db.commit()
    return redirect(f"/bookings/{booking.id}")



@app.get("/bookings")
def bookings_page(req: Request, state: str = "", db: Session = Depends(get_db)):
    query = db.query(Booking)
    if state in ("booked", "checked_in", "checked_out", "cancelled"):
        query = query.filter(Booking.status == state)
    return templates.TemplateResponse(
        request=req,
        name="bookings.html",
        context={"bookings": query.order_by(Booking.check_in.desc()).all(), "state": state},
    )


@app.get("/bookings/{booking_id}")
def booking_detail(req: Request, booking_id: int, db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        return error_page(req, "Booking not found.", "/bookings", 404)
    return templates.TemplateResponse(
        request=req, name="booking_detail.html",
        context={"b": b, "bill": bill(b), "today": date.today()},
    )


@app.post("/bookings/{booking_id}/checkin")
def check_in_guest(req: Request, booking_id: int, db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        return error_page(req, "Booking not found.", "/bookings", 404)
    back = f"/bookings/{b.id}"
    if b.status != "booked":
        return error_page(req, "Only a reserved booking can be checked in.", back)
    if b.check_in > date.today():
        return error_page(req, f"Check-in date is {b.check_in:%d %b %Y}. It's too early to check in.", back)
    if b.room.status != "available":
        return error_page(req, f"Room {b.room.room_number} is {b.room.status} right now.", back)
    b.status = "checked_in"
    b.room.status = "occupied"
    db.commit()
    return redirect(back)


@app.post("/bookings/{booking_id}/charges")
def add_charge(req: Request, booking_id: int, description: str = Form(), amount: float = Form(),
               db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        return error_page(req, "Booking not found.", "/bookings", 404)
    back = f"/bookings/{b.id}"
    if b.status != "checked_in":
        return error_page(req, "Charges can only be added while the guest is checked in.", back)
    try:
        c = ChargeIn(description=description.strip(), amount=amount)
    except ValidationError as e:
        return error_page(req, first_error(e), back)
    b.charges.append(Charge(description=c.description, amount=c.amount))
    db.commit()
    return redirect(back)


@app.post("/bookings/{booking_id}/checkout")
def check_out_guest(req: Request, booking_id: int, db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        return error_page(req, "Booking not found.", "/bookings", 404)
    if b.status != "checked_in":
        return error_page(req, "Only a checked-in guest can be checked out.", f"/bookings/{b.id}")
    # One commit: bill, booking status and room status are saved together or not at all
    b.total_amount = bill(b)["grand_total"]
    b.status = "checked_out"
    b.room.status = "available"
    db.commit()
    return redirect(f"/bookings/{b.id}/invoice")


@app.post("/bookings/{booking_id}/cancel")
def cancel_booking(req: Request, booking_id: int, db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        return error_page(req, "Booking not found.", "/bookings", 404)
    if b.status != "booked":
        return error_page(req, "Only a reserved booking can be cancelled.", f"/bookings/{b.id}")
    b.status = "cancelled"
    db.commit()
    return redirect(f"/bookings/{b.id}")


@app.get("/bookings/{booking_id}/invoice")
def invoice(req: Request, booking_id: int, db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        return error_page(req, "Booking not found.", "/bookings", 404)
    return templates.TemplateResponse(request=req, name="invoice.html", context={"b": b, "bill": bill(b)})


@app.get("/api/stats")
def api_stats(db: Session = Depends(get_db)):
    today = date.today()
    rooms = db.query(Room).all()
    count = lambda s: sum(1 for r in rooms if r.status == s)
    return {
        "date": today.isoformat(),
        "rooms_total": len(rooms),
        "rooms_available": count("available"),
        "rooms_occupied": count("occupied"),
        "rooms_maintenance": count("maintenance"),
        "arrivals_today": db.query(Booking).filter(Booking.status == "booked", Booking.check_in == today).count(),
        "departures_due": db.query(Booking).filter(Booking.status == "checked_in", Booking.check_out <= today).count(),
        "revenue_this_month": db.query(func.coalesce(func.sum(Booking.total_amount), 0))
        .filter(Booking.status == "checked_out", Booking.check_out >= today.replace(day=1)).scalar(),
    }