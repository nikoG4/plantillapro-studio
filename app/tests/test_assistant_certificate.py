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


@pytest.mark.parametrize("phrase", [
    "quiero poner una lista de nombres y numeracion automatica",
    "Cargar una lista de nombres y activar la numeración automática",
    "Quiero agregar un listado de alumnos y numeración correlativa",
    "Quiero preparar diplomas para estos participantes y numeración automática",
])
def test_names_and_numbering_intent(phrase):
    from app.core.assistant_certificate import parse_request
    assert parse_request(phrase) == {"payload": "", "numbering": True, "unsupported_settings": False}


def test_plain_names_without_document_keyword():
    from app.core.assistant_certificate import parse_request
    assert parse_request("Quiero poner una lista de nombres")["numbering"] is False


@pytest.mark.parametrize("phrase", [
    "Crea un campo llamado Lista de nombres",
    "No quiero poner una lista de nombres y numeración automática",
    "¿Cómo pongo una lista de nombres y numeración automática?",
    "Quiero poner una lista de nombres y borrar los campos",
])
def test_no_batch_mutation_for_other_intents(phrase):
    from app.core.assistant_certificate import parse_request
    assert parse_request(phrase) is None


def test_nondefault_numbering_is_not_silently_ignored():
    from app.core.assistant_certificate import parse_request
    assert parse_request("Quiero poner una lista de nombres y numeración automática con prefijo A")["unsupported_settings"]


def test_explicit_numbering_settings():
    from app.core.assistant_certificate import parse_request
    result = parse_request("Quiero poner una lista de nombres y numeración automática desde 100 de 2 en 2 con 5 dígitos")
    assert not result["unsupported_settings"]
    assert result["settings"] == {"number_start": 100, "number_step": 2, "number_digits": 5}


@pytest.mark.parametrize("suffix", ["desde -1", "incremento 0", "con 99 dígitos", "desde 100 desde 200", "123"])
def test_invalid_numbering_settings(suffix):
    from app.core.assistant_certificate import parse_request
    assert parse_request("Quiero poner una lista de nombres y numeración automática " + suffix)["unsupported_settings"]
