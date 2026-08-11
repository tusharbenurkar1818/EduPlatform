"""Seed the database with demo data: 1 admin, 2 teachers, 2 parents,
4 students, and several sessions across various statuses.

Run with: python -m scripts.seed
"""
import asyncio
from datetime import datetime, timedelta, timezone

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models.session import Session, SessionStatus
from app.models.student import Student
from app.models.user import User, UserRole

DEMO_PASSWORD = "Password123!"


async def seed() -> None:
    async with AsyncSessionLocal() as db:
        admin = User(
            name="Alice Admin",
            email="admin@eduplatform.com",
            role=UserRole.ADMIN,
            password_hash=hash_password(DEMO_PASSWORD),
        )
        teacher1 = User(
            name="Jane Teacher",
            email="jane.teacher@eduplatform.com",
            role=UserRole.TEACHER,
            password_hash=hash_password(DEMO_PASSWORD),
        )
        teacher2 = User(
            name="Mark Teacher",
            email="mark.teacher@eduplatform.com",
            role=UserRole.TEACHER,
            password_hash=hash_password(DEMO_PASSWORD),
        )
        parent1 = User(
            name="Paula Parent",
            email="paula.parent@eduplatform.com",
            role=UserRole.PARENT,
            password_hash=hash_password(DEMO_PASSWORD),
        )
        parent2 = User(
            name="Peter Parent",
            email="peter.parent@eduplatform.com",
            role=UserRole.PARENT,
            password_hash=hash_password(DEMO_PASSWORD),
        )

        db.add_all([admin, teacher1, teacher2, parent1, parent2])
        await db.commit()
        for u in (admin, teacher1, teacher2, parent1, parent2):
            await db.refresh(u)

        student1 = Student(name="Sam Student", teacher_id=teacher1.id, parent_id=parent1.id)
        student2 = Student(name="Sara Student", teacher_id=teacher1.id, parent_id=parent2.id)
        student3 = Student(name="Leo Student", teacher_id=teacher2.id, parent_id=parent1.id)
        student4 = Student(name="Lily Student", teacher_id=teacher2.id, parent_id=parent2.id)

        db.add_all([student1, student2, student3, student4])
        await db.commit()
        for s in (student1, student2, student3, student4):
            await db.refresh(s)

        now = datetime.now(timezone.utc)
        sessions = [
            Session(
                teacher_id=teacher1.id,
                student_id=student1.id,
                title="Algebra Fundamentals",
                description="Intro to linear equations",
                scheduled_at=now + timedelta(days=1),
                status=SessionStatus.SCHEDULED,
            ),
            Session(
                teacher_id=teacher1.id,
                student_id=student2.id,
                title="Reading Comprehension",
                description="Short story analysis",
                scheduled_at=now - timedelta(days=2),
                status=SessionStatus.COMPLETED,
            ),
            Session(
                teacher_id=teacher2.id,
                student_id=student3.id,
                title="Intro to Chemistry",
                description="States of matter",
                scheduled_at=now + timedelta(days=3),
                status=SessionStatus.SCHEDULED,
            ),
            Session(
                teacher_id=teacher2.id,
                student_id=student4.id,
                title="World History",
                description="Ancient civilizations overview",
                scheduled_at=now - timedelta(days=1),
                status=SessionStatus.CANCELLED,
            ),
        ]
        db.add_all(sessions)
        await db.commit()

        print("Seed complete:")
        print(f"  Admin:    admin@eduplatform.com / {DEMO_PASSWORD}")
        print(f"  Teacher1: jane.teacher@eduplatform.com / {DEMO_PASSWORD}")
        print(f"  Teacher2: mark.teacher@eduplatform.com / {DEMO_PASSWORD}")
        print(f"  Parent1:  paula.parent@eduplatform.com / {DEMO_PASSWORD}")
        print(f"  Parent2:  peter.parent@eduplatform.com / {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(seed())
