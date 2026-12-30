from app import app
def test_health_endpoint():

    with app.test_client() as client:

        response = client.get("/api/health")

        assert response.status_code == 200

        assert response.get_json()["status"] == "healthy"