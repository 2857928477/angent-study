from backend.app.core.security import generate_token, hash_password, hash_token, verify_password


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("s3cret-pass")

    assert hashed != "s3cret-pass"
    assert verify_password("s3cret-pass", hashed)
    assert not verify_password("wrong-pass", hashed)


def test_token_hash_is_stable() -> None:
    digest = hash_token("abc-123")

    assert digest == hash_token("abc-123")
    assert digest != hash_token("abc-124")
    assert len(digest) == 64


def test_generate_token_produces_unique_values() -> None:
    first = generate_token()
    second = generate_token()

    assert first != second
    assert len(first) > 16
