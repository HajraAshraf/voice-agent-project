from sqlalchemy import select

from app.database import SessionLocal
from app.models import Document, DocumentSource
from tests.helpers import TEST_ADMIN_KEY, TEST_AGENT_KEY
from tests.pdfs import make_pdf

ADMIN = {"Authorization": f"Bearer {TEST_ADMIN_KEY}"}
GIFT_CARDS = "Meridian gift cards never expire. They can't be exchanged for cash."


def pdf_upload(data: bytes, name: str = "gift-cards.pdf"):
    return {"file": (name, data, "application/pdf")}


async def test_the_admin_api_needs_the_admin_key(client, policies):
    missing = await client.get("/admin/documents")
    wrong = await client.get("/admin/documents", headers={"Authorization": "Bearer guess"})
    agent = await client.get(
        "/admin/documents", headers={"Authorization": f"Bearer {TEST_AGENT_KEY}"}
    )
    upload = await client.post("/admin/documents", files=pdf_upload(make_pdf(GIFT_CARDS)))

    assert {missing.status_code, wrong.status_code, agent.status_code, upload.status_code} == {401}


async def test_upload_list_and_delete(client, policies):
    uploaded = await client.post(
        "/admin/documents", files=pdf_upload(make_pdf(GIFT_CARDS, "Page two")), headers=ADMIN
    )
    assert uploaded.status_code == 201
    document = uploaded.json()
    assert document["title"] == "Gift cards"
    assert (document["pages"], document["passages"], document["source"]) == (2, 2, "upload")

    listed = (await client.get("/admin/documents", headers=ADMIN)).json()
    assert [entry["source"] for entry in listed][:4] == ["sample"] * 4
    assert document["id"] in [entry["id"] for entry in listed]

    deleted = await client.delete(f"/admin/documents/{document['id']}", headers=ADMIN)
    assert deleted.status_code == 204
    listed = (await client.get("/admin/documents", headers=ADMIN)).json()
    assert document["id"] not in [entry["id"] for entry in listed]


async def test_an_unreadable_file_is_refused_with_a_reason(client, policies):
    response = await client.post(
        "/admin/documents", files=pdf_upload(b"not a pdf", "notes.pdf"), headers=ADMIN
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "That file isn't a PDF."


async def test_samples_cannot_be_deleted(client, policies):
    async with SessionLocal() as session:
        sample = await session.scalar(
            select(Document).where(Document.source == DocumentSource.SAMPLE).limit(1)
        )
    assert sample is not None

    response = await client.delete(f"/admin/documents/{sample.id}", headers=ADMIN)

    assert response.status_code == 403
