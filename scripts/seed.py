from passlib.context import CryptContext
from sqlalchemy.orm import sessionmaker

from microservices.auth_membership.database import Base as AuthBase, engine as auth_engine
from microservices.auth_membership.models import Member, User, UserRole
from microservices.catalogue.database import Base as CatalogueBase, engine as catalogue_engine
from microservices.catalogue.models import Author, Book, BookCopy, Category

passwords = CryptContext(schemes=["bcrypt"], deprecated="auto")


def seed_auth_membership() -> None:
    AuthBase.metadata.create_all(bind=auth_engine)
    Session = sessionmaker(bind=auth_engine)
    with Session() as db:
        if not db.query(User).filter_by(email="librarian@library.com").first():
            db.add(User(
                email="librarian@library.com",
                password_hash=passwords.hash("Library@123"),
                full_name="Library Admin",
                role=UserRole.LIBRARIAN,
            ))
        if not db.query(User).filter_by(email="member@library.com").first():
            member_user = User(
                email="member@library.com",
                password_hash=passwords.hash("Member@123"),
                full_name="Demo Member",
                role=UserRole.MEMBER,
            )
            member_user.member = Member(
                membership_no="MEM-DEMO-1001",
                phone="9000000000",
                address="Library Road",
            )
            db.add(member_user)
        db.commit()


def seed_catalogue() -> None:
    CatalogueBase.metadata.create_all(bind=catalogue_engine)
    Session = sessionmaker(bind=catalogue_engine)
    with Session() as db:
        if not db.query(Book).filter_by(isbn="9780132350884").first():
            author = Author(name="Robert C. Martin")
            category = Category(name="Software Engineering")
            book = Book(
                isbn="9780132350884",
                title="Clean Code",
                author=author,
                category=category,
                publisher="Prentice Hall",
                published_year=2008,
            )
            db.add(book)
            db.flush()
            db.add_all([
                BookCopy(book_id=book.id, barcode=f"BC-DEMO-{number:03d}",
                         shelf_location="A-01")
                for number in range(1, 4)
            ])
        db.commit()


def seed() -> None:
    seed_auth_membership()
    seed_catalogue()
    print("Seed complete. Demo account passwords are listed in README.md.")


if __name__ == "__main__":
    seed()
