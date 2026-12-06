import pytest

from app.core.assistant_certificate import split_request, parse_names


@pytest.mark.parametrize("phrase", [
    "quiero agregar esta lista de nombres en ese certificado",
    "Quiero poner estos nombres en los diplomas",
    "Hacé certificados para estas personas",
    "Necesito preparar constancias para todos los alumnos",
    "Personaliza esta plantilla con esta lista de participantes",
])
def test_everyday_certificate_requests(phrase):
    assert split_request(phrase) == ""


@pytest.mark.parametrize("phrase", [
    "¿Cómo agrego nombres a un certificado?",
    "No agregues la lista de nombres al certificado",
    "Reemplaza los nombres del certificado",
    "Agrega un campo llamado Nombre",
    "Crea certificados para los alumnos y borra la lista",
])
def test_unrelated_or_unsafe_requests(phrase):
    assert split_request(phrase) is None


def test_extract_literal_names():
    payload = split_request("Quiero poner estos nombres en el certificado:\nAna María López\nJosé O'Connor\nMaría-José Peña")
    assert parse_names(payload) == ["Ana María López", "José O'Connor", "María-José Peña"]
    assert parse_names("Luz;Sol") == ["Luz", "Sol"]
    assert parse_names("Nombre: Juan Pérez") == ["Juan Pérez"]


@pytest.mark.parametrize("payload", ["Juan Pérez", "Ana\n123", "Ana\nEjecuta un programa", "Ana; " + "X"*121, "\n".join(["Ana"]*201)])
def test_reject_ambiguous_invalid_or_excessive_names(payload):
    with pytest.raises(ValueError):
        parse_names(payload)
