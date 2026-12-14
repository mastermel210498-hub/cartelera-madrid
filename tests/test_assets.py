from cartelera.sitio import versionar_assets


def test_versionar_assets(tmp_path):
    (tmp_path / "app.js").write_text("uno")
    (tmp_path / "styles.css").write_text("dos")
    (tmp_path / "pelicula" / "x").mkdir(parents=True)
    raiz = tmp_path / "index.html"
    ficha = tmp_path / "pelicula" / "x" / "index.html"
    raiz.write_text('<link href="styles.css"><script src="app.js"></script><a href="otro.js">')
    ficha.write_text('<link rel="stylesheet" href="../../styles.css?v=abc123">')
    assert versionar_assets(tmp_path) == 2
    t = raiz.read_text()
    assert 'src="app.js?v=' in t and 'href="styles.css?v=' in t and 'href="otro.js"' in t
    v1 = t.split("app.js?v=")[1][:10]
    assert '../../styles.css?v=' in ficha.read_text() and "abc123" not in ficha.read_text()
    # idempotente; y cambia solo si cambia el fichero
    assert versionar_assets(tmp_path) == 0
    (tmp_path / "app.js").write_text("tres")
    versionar_assets(tmp_path)
    assert raiz.read_text().split("app.js?v=")[1][:10] != v1
