"""API do admin dos erros apontados (spec 033): fila anonimizada, contador e decisao."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text

from tests.integration.ambiente_apontamentos import Ambiente, ambiente  # noqa: F401

pytestmark = [pytest.mark.integration, pytest.mark.autenticacao_real]


async def _decidir(a: Ambiente, ap: object, situacao: str, **extra: object):  # type: ignore[no-untyped-def]
    return await a.cliente.post(
        f"/admin/apontamentos/{ap}/decisao",
        json={"situacao": situacao, **extra},
        headers=a.cookie_admin,
    )


async def _apontar_na_b(a: Ambiente) -> str:
    r = await a.cliente.post(
        f"/lojas/{a.loja_b}/apontamentos",
        json={"mensagem_id": str(a.msg_ia_b), "correcao": "certo na B"},
        headers=a.cookie_b,
    )
    assert r.status_code == 201
    return str(r.json()["id"])


async def test_fila_filtra_e_anonimiza(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap_a = await a.apontar(
        "Chame a Maria Souza no 11 98888-7777 só depois de checar o estoque",
        motivo="Maria Souza pediu retorno",
    )
    ap_b = await _apontar_na_b(a)

    fila = (await a.cliente.get("/admin/apontamentos", headers=a.cookie_admin)).json()

    assert fila["total"] == 2
    assert [i["id"] for i in fila["itens"]] == [str(ap_a), ap_b]  # o mais antigo primeiro
    da_a = fila["itens"][0]
    assert da_a["loja_nome"] == "Loja A" and da_a["loja_id"] == str(a.loja_a)
    assert da_a["origem"] == "conversa" and da_a["situacao"] == "pendente"
    assert da_a["texto_original"] == (
        "Oi [cliente]! O iPhone 15 sai por R$ 5.000. Me chama no [telefone]"
    )
    assert da_a["correcao"] == "Chame a [cliente] no [telefone] só depois de checar o estoque"
    assert da_a["motivo"] == "[cliente] pediu retorno"
    # o original continua guardado, como a loja ve
    loja = (await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_a)).json()
    assert "Maria Souza" in loja["itens"][0]["texto_original"]

    so_a = (
        await a.cliente.get(
            "/admin/apontamentos", params={"loja_id": str(a.loja_a)}, headers=a.cookie_admin
        )
    ).json()
    assert [i["id"] for i in so_a["itens"]] == [str(ap_a)]

    await _decidir(a, ap_a, "nao_e_erro")
    pendentes = (
        await a.cliente.get(
            "/admin/apontamentos", params={"situacao": "pendente"}, headers=a.cookie_admin
        )
    ).json()
    assert [i["id"] for i in pendentes["itens"]] == [ap_b]
    decididos = (
        await a.cliente.get(
            "/admin/apontamentos", params={"situacao": "nao_e_erro"}, headers=a.cookie_admin
        )
    ).json()
    assert [i["id"] for i in decididos["itens"]] == [str(ap_a)]


async def test_contador_pendentes(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    url = "/admin/apontamentos/pendentes"
    assert (await a.cliente.get(url, headers=a.cookie_admin)).json() == {"total": 0}
    ap = await a.apontar()
    await _apontar_na_b(a)
    assert (await a.cliente.get(url, headers=a.cookie_admin)).json() == {"total": 2}
    await _decidir(a, ap, "resolvido")
    assert (await a.cliente.get(url, headers=a.cookie_admin)).json() == {"total": 1}


async def test_decidir_com_nota(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()

    r = await _decidir(a, ap, "nao_e_erro", nota="  O preço estava certo  ")

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert (corpo["apontamento_id"], corpo["situacao"]) == (str(ap), "nao_e_erro")
    assert corpo["nota_equipe"] == "O preço estava certo" and corpo["regra"] is None
    assert corpo["decidido_em"] is not None
    async with a.factory() as s:
        linha = (
            await s.execute(
                text("select situacao, nota_equipe, decidido_por from apontamentos where id = :i"),
                {"i": ap},
            )
        ).one()
    assert tuple(linha) == ("nao_e_erro", "O preço estava certo", a.admin)


async def test_vira_regra_cria_a_regra_da_loja(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()

    r = await _decidir(
        a,
        ap,
        "virou_regra",
        nota="Virou regra",
        regra="Nunca ofereça modelo sem estoque; ofereça o mais próximo disponível.",
    )

    assert r.status_code == 200, r.text
    regra = r.json()["regra"]
    assert regra["texto"].startswith("Nunca ofereça modelo sem estoque")
    assert regra["apontamento_id"] == str(ap)
    da_loja = (await a.cliente.get(f"/lojas/{a.loja_a}/regras-equipe", headers=a.cookie_a)).json()
    assert [x["id"] for x in da_loja] == [regra["id"]]
    da_outra = (await a.cliente.get(f"/lojas/{a.loja_b}/regras-equipe", headers=a.cookie_b)).json()
    assert da_outra == []


async def test_vira_regra_acima_de_300_caracteres_422_e_nada_muda(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    r = await _decidir(a, ap, "virou_regra", regra="x" * 301)
    assert r.status_code == 422 and r.json()["erros"][0]["caminho"] == "regra"
    pendentes = (
        await a.cliente.get("/admin/apontamentos/pendentes", headers=a.cookie_admin)
    ).json()
    assert pendentes == {"total": 1}


async def test_vira_regra_no_limite_de_30_409_e_continua_pendente(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    for i in range(30):
        r = await a.cliente.post(
            f"/admin/lojas/{a.loja_a}/regras-equipe",
            json={"texto": f"regra {i}"},
            headers=a.cookie_admin,
        )
        assert r.status_code == 201
    ap = await a.apontar()

    r = await _decidir(a, ap, "virou_regra", regra="a 31a")

    assert r.status_code == 409 and r.json()["codigo"] == "limite_regras"
    lista = (await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_a)).json()
    assert lista["itens"][0]["situacao"] == "pendente"
    regras = (await a.cliente.get(f"/lojas/{a.loja_a}/regras-equipe", headers=a.cookie_a)).json()
    assert len(regras) == 30


async def test_decidir_duas_vezes_409(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    assert (await _decidir(a, ap, "resolvido")).status_code == 200
    segunda = await _decidir(a, ap, "nao_e_erro")
    assert segunda.status_code == 409 and segunda.json()["codigo"] == "apontamento_travado"


async def test_decidir_com_regra_numa_decisao_que_nao_e_regra_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    r = await _decidir(a, ap, "resolvido", regra="uma regra")
    assert r.status_code == 422 and r.json()["erros"][0]["caminho"] == "regra"


async def test_decidir_pendente_ou_situacao_invalida_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    pendente = await _decidir(a, ap, "pendente")
    assert pendente.status_code == 422 and pendente.json()["erros"][0]["caminho"] == "situacao"
    assert (await _decidir(a, ap, "outra")).status_code == 422


async def test_decidir_inexistente_404(ambiente: Ambiente) -> None:  # noqa: F811
    assert (await _decidir(ambiente, uuid4(), "resolvido")).status_code == 404


async def test_login_de_loja_nas_rotas_de_admin_403(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    for metodo, url, corpo in (
        ("GET", "/admin/apontamentos", None),
        ("GET", "/admin/apontamentos/pendentes", None),
        ("POST", f"/admin/apontamentos/{ap}/decisao", {"situacao": "resolvido"}),
        ("GET", f"/admin/lojas/{a.loja_a}/regras-equipe", None),
        ("POST", f"/admin/lojas/{a.loja_a}/regras-equipe", {"texto": "x"}),
        ("PUT", f"/admin/lojas/{a.loja_a}/regras-equipe/{uuid4()}", {"texto": "x"}),
        ("DELETE", f"/admin/lojas/{a.loja_a}/regras-equipe/{uuid4()}", None),
    ):
        r = await a.cliente.request(metodo, url, json=corpo, headers=a.cookie_a)
        assert r.status_code == 403, (metodo, url, r.text)
        sem_login = await a.cliente.request(metodo, url, json=corpo)
        assert sem_login.status_code == 401, (metodo, url)


async def test_fila_traz_o_lead_da_conversa_e_segue_anonimizada(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    await a.apontar("Chame a Maria Souza")

    fila = (await a.cliente.get("/admin/apontamentos", headers=a.cookie_admin)).json()

    [item] = fila["itens"]
    assert item["lead_id"] == str(a.lead_a)
    assert item["correcao"] == "Chame a [cliente]"
    assert "Maria" not in item["texto_original"]


async def test_fila_de_conversa_apagada_vem_com_lead_nulo(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    async with a.factory() as s:
        await s.execute(text("DELETE FROM conversas WHERE id = :id"), {"id": a.conversa_a})
        await s.commit()

    fila = (await a.cliente.get("/admin/apontamentos", headers=a.cookie_admin)).json()

    [item] = fila["itens"]
    assert (item["id"], item["conversa_id"], item["lead_id"]) == (str(ap), None, None)
    assert fila["total"] == 1
