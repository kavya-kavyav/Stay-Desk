from database import Base
from sqlalchemy import Column,Integer,String,Date,Float,ForeignKey,CheckConstraint
from sqlalchemy.orm import relationship


class RoomType(Base):
    __tablename__ ="room_types"
    id = Column(Integer,primary_key=True,index=True)
    name = Column(String, nullable=False, unique=True)
    price_per_night = Column(Float, nullable=False)
    capacity = Column(Integer, nullable=False)

    rooms = relationship("Room", back_populates="room_type")


class Room(Base):
    __tablename__ = "rooms"
    id = Column(Integer, primary_key=True, index=True)
    room_number = Column(String, nullable=False, unique=True)
    room_type_id = Column(Integer, ForeignKey("room_types.id"), nullable=False)
    status = Column(String, nullable=False, default="available")  # available, occupied, maintenance

    room_type = relationship("RoomType", back_populates="rooms")
    bookings = relationship("Booking", back_populates="room")


class Guest(Base):
    __tablename__ = "guests"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    email = Column(String)
    id_proof = Column(String)
    address = Column(String)

    bookings = relationship("Booking", back_populates="guest")


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (CheckConstraint("check_out > check_in", name="ck_dates"),)

    id = Column(Integer, primary_key=True, index=True)
    guest_id = Column(Integer, ForeignKey("guests.id"), nullable=False)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False, index=True)
    check_in = Column(Date, nullable=False)
    check_out = Column(Date, nullable=False)
    status = Column(String, nullable=False, default="booked")  # booked, checked_in, checked_out, cancelled
    rate_per_night = Column(Float, nullable=False)  # price saved at booking time
    total_amount = Column(Float, nullable=False, default=0)

    guest = relationship("Guest", back_populates="bookings")
    room = relationship("Room", back_populates="bookings")
    charges = relationship("Charge", back_populates="booking", cascade="all, delete-orphan")


class Charge(Base):
    __tablename__ = "charges"
    id = Column(Integer, primary_key=True, index=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False, index=True)
    description = Column(String, nullable=False)
    amount = Column(Float, nullable=False)

    booking = relationship("Booking", back_populates="charges")