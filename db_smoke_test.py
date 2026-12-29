
from app.database.postgres import create_db_engine, get_session_factory
from app.database.repositories import PostgresRepository, DoubleBookingError
from app.database.mongo import MongoRepository
from app.database.models import Appointment, Customer, Technician
from sqlalchemy import delete

CUSTOMER_1 = "DBTEST_C001"
CUSTOMER_2 = "DBTEST_C002"
TECHNICIAN = "DBTEST_T001"
VISIT_1 = "DBTEST_V001"
VISIT_2 = "DBTEST_V002"
DATE = "2099-01-01"
SLOT = "DBTEST_10:00-11:00"

engine = create_db_engine()
sessions = get_session_factory(engine)
pg = PostgresRepository(sessions)
mongo = MongoRepository()

try:
    # PostgreSQL: insert customers and technician
    pg.upsert_customer(CUSTOMER_1, "Database Test Customer 1")
    pg.upsert_customer(CUSTOMER_2, "Database Test Customer 2")
    pg.upsert_technician(TECHNICIAN, "Database Test Technician")

    # PostgreSQL: create and read appointment
    pg.book_appointment(
        VISIT_1, CUSTOMER_1, "Test refrigerator repair",
        DATE, SLOT, TECHNICIAN
    )
    appointment = pg.get_appointment(VISIT_1)
    assert appointment is not None
    print("PASS: PostgreSQL appointment insert and read")

    # PostgreSQL: verify duplicate booking is rejected
    try:
        pg.book_appointment(
            VISIT_2, CUSTOMER_2, "Test AC repair",
            DATE, SLOT, TECHNICIAN
        )
        raise AssertionError("Duplicate booking was incorrectly accepted")
    except DoubleBookingError:
        print("PASS: PostgreSQL rejected duplicate technician booking")

    # MongoDB: insert and read transcript
    mongo.log_transcript(
        customer_id=CUSTOMER_1,
        visit_id=VISIT_1,
        agent_name="DB Test Agent",
        raw_customer_input="This is a database test",
        agent_response="Test response",
        language="English",
    )
    transcripts = mongo.get_transcripts(CUSTOMER_1)
    assert any(t["visit_id"] == VISIT_1 for t in transcripts)
    print("PASS: MongoDB transcript insert and read")

finally:
    # Remove only records created by this test
    with sessions() as session:
        session.execute(delete(Appointment).where(
            Appointment.visit_id.in_([VISIT_1, VISIT_2])
        ))
        session.execute(delete(Customer).where(
            Customer.customer_id.in_([CUSTOMER_1, CUSTOMER_2])
        ))
        session.execute(delete(Technician).where(
            Technician.technician_id == TECHNICIAN
        ))
        session.commit()

    mongo.transcripts.delete_many({
        "customer_id": CUSTOMER_1,
        "visit_id": VISIT_1,
        "agent_name": "DB Test Agent",
    })
    mongo._client.close()
    engine.dispose()
    print("Test records cleaned up.")
