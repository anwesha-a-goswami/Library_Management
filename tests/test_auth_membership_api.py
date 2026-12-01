def test_member_registration_login_profile_and_role_checks(auth_client):
    registration = auth_client.post("/auth/register", json={
        "email": "new.member@example.com",
        "password": "SecureMemberPass123",
        "full_name": "New Member",
    })
    assert registration.status_code == 201

    login = auth_client.post("/auth/login", json={
        "email": "new.member@example.com",
        "password": "SecureMemberPass123",
    })
    assert login.status_code == 200
    member_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    profile = auth_client.get("/members/me", headers=member_headers)
    assert profile.status_code == 200
    assert profile.json()["email"] == "new.member@example.com"
    assert auth_client.get("/members", headers=member_headers).json()["detail"]["code"] == "forbidden"
    assert auth_client.post("/auth/register", json={
        "email": "new.member@example.com",
        "password": "SecureMemberPass123",
        "full_name": "Duplicate Member",
    }).status_code == 409
    assert auth_client.post("/auth/login", json={
        "email": "new.member@example.com",
        "password": "wrong-password",
    }).status_code == 401


def test_registration_rejects_weak_password(auth_client):
    response = auth_client.post("/auth/register", json={
        "email": "weak.password@example.com",
        "password": "short",
        "full_name": "Weak Password",
    })

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation_error"
