def test_catalogue_role_search_copy_and_soft_delete(catalogue_client, access_token):
    librarian_headers = {"Authorization": f"Bearer {access_token('LIBRARIAN')}"}
    member_headers = {"Authorization": f"Bearer {access_token('MEMBER')}"}

    created = catalogue_client.post("/books", headers=librarian_headers, json={
        "isbn": "9780132350884",
        "title": "Clean Code",
        "author_name": "Robert C. Martin",
        "category_name": "Software Engineering",
        "published_year": 2008,
    })
    assert created.status_code == 201
    book_id = created.json()["id"]

    copies = catalogue_client.post(
        f"/books/{book_id}/copies", headers=librarian_headers,
        json={"quantity": 2, "shelf_location": "A-01"},
    )
    assert copies.status_code == 201
    assert copies.json()["created"] == 2
    assert catalogue_client.get("/books?title=Clean", headers=member_headers).json()["total"] == 1
    assert catalogue_client.post("/books", headers=member_headers, json={
        "isbn": "9780000000000",
        "title": "Forbidden",
        "author_name": "Someone",
        "category_name": "Other",
    }).status_code == 403

    assert catalogue_client.delete(f"/books/{book_id}", headers=librarian_headers).status_code == 204
    assert catalogue_client.get(f"/books/{book_id}", headers=member_headers).status_code == 404


def test_catalogue_requires_a_token(catalogue_client):
    assert catalogue_client.get("/books").status_code == 401
    missing = catalogue_client.get("/not-a-route")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "not_found"
