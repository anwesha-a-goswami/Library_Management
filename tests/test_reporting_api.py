def test_reporting_paginates_live_circulation_data(
    reporting_client, access_token, monkeypatch,
):
    from microservices.reporting import services as reports

    def fake_report_data(path, params):
        if path == "most-borrowed":
            return {"items": [{"title": "Book A", "borrow_count": 2}],
                    "total": 1, "page": params["page"], "size": params["size"]}
        return {"items": [{"membership_no": "MEM-1", "loan_count": 2}],
                "total": 1, "page": params["page"], "size": params["size"]}

    monkeypatch.setattr(reports, "report_data", fake_report_data)
    headers = {"Authorization": f"Bearer {access_token('LIBRARIAN')}"}

    response = reporting_client.get("/reports/most-borrowed?page=1&size=1", headers=headers)
    assert response.status_code == 200
    assert response.json()["items"] == [{"title": "Book A", "borrow_count": 2}]
    activity = reporting_client.get("/reports/member-activity?membership_no=MEM-1",
                                    headers=headers)
    assert activity.json()["items"] == [{"membership_no": "MEM-1", "loan_count": 2}]
