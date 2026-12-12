from time import perf_counter

from app.db import browse, migrate, uid


def test_50k(tmp_path):
    c = migrate(tmp_path / "scale.sqlite")
    c.executemany(
        "INSERT INTO nodes VALUES(?,NULL,?,?,?,NULL,0,'','','folder',1,1,0,0,1)",
        ((uid(), f"Каталог {i}", f"каталог {i}", f"Каталог {i}") for i in range(50000)),
    )
    c.commit()
    start = perf_counter()
    page = browse(c, section="search", q="ЛОГ 492")
    print(f"FTS {1000 * (perf_counter() - start):.1f} ms")
    assert page["total"] == 111
    assert len(browse(c, offset=49000)["items"]) == 150
    c.close()
