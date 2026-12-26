"""API de loja dos erros apontados (spec 033): apontar, editar, retirar, listar, ler regras."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text

from tests.integration.ambiente_apontamentos import Ambiente, ambiente  # noqa: F401

pytestmark = [pytest.mark.integration, pytest.mark.autenticacao_real]


async def test_apontar_mensagem_da_ia(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    r = await a.cliente.post(
        f"/lojas/{a.loja_a}/apontamentos",
        json={
            "mensagem_id": str(a.msg_ia),
            "correcao": "  Não temos o 15 em estoque, só o 14  ",
            "motivo": "Sem estoque",
        },
        headers=a.cookie_a,
    )

    assert r.status_code == 201, r.text
    corpo = r.json()
    assert corpo["situacao"] == "pendente"
    assert corpo["conversa_id"] == str(a.conversa_a)
    assert corpo["mensagem_id"] == str(a.msg_ia)
    assert corpo["usuario_id"] == str(a.usuario_a)
    assert corpo["origem"] == "conversa"
    assert corpo["texto_original"].startswith("Oi Maria Souza! O iPhone 15 sai por R$ 5.000")
    assert corpo["correcao"] == "Não temos o 15 em estoque, só o 14"
    assert corpo["motivo"] == "Sem estoque"
    assert corpo["nota_equipe"] is None and corpo["decidido_em"] is None


async def test_mensagem_do_simulador_vira_origem_simulador(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    r = await a.cliente.post(
        f"/lojas/{a.loja_a}/apontamentos",
        json={"mensagem_id": str(a.msg_ia_simulador), "correcao": "certo"},
        headers=a.cookie_a,
    )
    assert r.status_code == 201
    assert r.json()["origem"] == "simulador"


async def test_correcao_vazia_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    r = await a.cliente.post(
        f"/lojas/{a.loja_a}/apontamentos",
        json={"mensagem_id": str(a.msg_ia), "correcao": "   "},
        headers=a.cookie_a,
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "correcao"
    lista = await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_a)
    assert lista.json()["total"] == 0


async def test_correcao_e_motivo_longos_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    longa = await a.cliente.post(
        f"/lojas/{a.loja_a}/apontamentos",
        json={"mensagem_id": str(a.msg_ia), "correcao": "x" * 2001},
        headers=a.cookie_a,
    )
    assert (longa.status_code, longa.json()["erros"][0]["caminho"]) == (422, "correcao")
    motivo = await a.cliente.post(
        f"/lojas/{a.loja_a}/apontamentos",
        json={"mensagem_id": str(a.msg_ia), "correcao": "ok", "motivo": "x" * 1001},
        headers=a.cookie_a,
    )
    assert (motivo.status_code, motivo.json()["erros"][0]["caminho"]) == (422, "motivo")


async def test_correcao_ausente_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    r = await a.cliente.post(
        f"/lojas/{a.loja_a}/apontamentos",
        json={"mensagem_id": str(a.msg_ia)},
        headers=a.cookie_a,
    )
    assert r.status_code == 422


async def test_mensagem_que_nao_e_da_ia_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    r = await a.cliente.post(
        f"/lojas/{a.loja_a}/apontamentos",
        json={"mensagem_id": str(a.msg_cliente), "correcao": "certo"},
        headers=a.cookie_a,
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "mensagem_id"


async def test_mensagem_de_outra_loja_ou_inexistente_404(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    for mensagem in (a.msg_ia_b, uuid4()):
        r = await a.cliente.post(
            f"/lojas/{a.loja_a}/apontamentos",
            json={"mensagem_id": str(mensagem), "correcao": "certo"},
            headers=a.cookie_a,
        )
        assert r.status_code == 404, r.text


async def test_outra_loja_e_admin_nao_apontam(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    corpo = {"mensagem_id": str(a.msg_ia), "correcao": "certo"}
    de_outra = await a.cliente.post(
        f"/lojas/{a.loja_a}/apontamentos", json=corpo, headers=a.cookie_b
    )
    assert de_outra.status_code == 403
    do_admin = await a.cliente.post(
        f"/lojas/{a.loja_a}/apontamentos", json=corpo, headers=a.cookie_admin
    )
    assert do_admin.status_code == 403
    sem_login = await a.cliente.post(f"/lojas/{a.loja_a}/apontamentos", json=corpo)
    assert sem_login.status_code == 401


async def test_editar_pendente(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    r = await a.cliente.patch(
        f"/lojas/{a.loja_a}/apontamentos/{ap}",
        json={"correcao": "Só temos o 14", "motivo": None},
        headers=a.cookie_a,
    )
    assert r.status_code == 200, r.text
    assert (r.json()["correcao"], r.json()["motivo"]) == ("Só temos o 14", None)


async def test_editar_com_correcao_vazia_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    r = await a.cliente.patch(
        f"/lojas/{a.loja_a}/apontamentos/{ap}", json={"correcao": ""}, headers=a.cookie_a
    )
    assert r.status_code == 422 and r.json()["erros"][0]["caminho"] == "correcao"


async def _decidir(a: Ambiente, ap: object, situacao: str = "nao_e_erro", **extra: object):  # type: ignore[no-untyped-def]
    return await a.cliente.post(
        f"/admin/apontamentos/{ap}/decisao",
        json={"situacao": situacao, **extra},
        headers=a.cookie_admin,
    )


async def test_editar_decidido_409(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    assert (await _decidir(a, ap)).status_code == 200

    editar = await a.cliente.patch(
        f"/lojas/{a.loja_a}/apontamentos/{ap}", json={"correcao": "outra"}, headers=a.cookie_a
    )
    assert editar.status_code == 409
    assert editar.json()["codigo"] == "apontamento_travado"
    retirar = await a.cliente.delete(f"/lojas/{a.loja_a}/apontamentos/{ap}", headers=a.cookie_a)
    assert retirar.status_code == 409


async def test_retirar_pendente(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    r = await a.cliente.delete(f"/lojas/{a.loja_a}/apontamentos/{ap}", headers=a.cookie_a)
    assert r.status_code == 204
    lista = await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_a)
    assert lista.json()["total"] == 0


async def test_editar_e_retirar_de_outra_loja_404(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    # a loja B usa a propria URL (a URL da A daria 403) e nao enxerga o apontamento da A
    editar = await a.cliente.patch(
        f"/lojas/{a.loja_b}/apontamentos/{ap}", json={"correcao": "x"}, headers=a.cookie_b
    )
    assert editar.status_code == 404
    retirar = await a.cliente.delete(f"/lojas/{a.loja_b}/apontamentos/{ap}", headers=a.cookie_b)
    assert retirar.status_code == 404
    inexistente = await a.cliente.delete(
        f"/lojas/{a.loja_a}/apontamentos/{uuid4()}", headers=a.cookie_a
    )
    assert inexistente.status_code == 404
    lista = await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_a)
    assert lista.json()["total"] == 1


async def test_loja_ve_decisao_e_nota(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    assert (await _decidir(a, ap, "resolvido", nota="Já corrigido na base")).status_code == 200

    lista = await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_a)

    [item] = lista.json()["itens"]
    assert item["situacao"] == "resolvido"
    assert item["nota_equipe"] == "Já corrigido na base"
    assert item["decidido_em"] is not None
    # a loja ve o texto como esta, sem anonimizar
    assert "Maria Souza" in item["texto_original"] and "98888-7777" in item["texto_original"]


async def test_listar_filtra_por_situacao_conversa_e_pagina(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    primeiro = await a.apontar("um")
    segundo = await a.apontar("dois")
    await _decidir(a, primeiro, "resolvido")
    url = f"/lojas/{a.loja_a}/apontamentos"

    todos = (await a.cliente.get(url, headers=a.cookie_a)).json()
    assert [i["id"] for i in todos["itens"]] == [str(segundo), str(primeiro)]  # mais recente 1o
    assert (todos["total"], todos["pagina"], todos["por_pagina"]) == (2, 1, 20)

    pendentes = (
        await a.cliente.get(url, params={"situacao": "pendente"}, headers=a.cookie_a)
    ).json()
    assert [i["id"] for i in pendentes["itens"]] == [str(segundo)]
    da_conversa = await a.cliente.get(
        url, params={"conversa_id": str(a.conversa_a)}, headers=a.cookie_a
    )
    assert da_conversa.json()["total"] == 2
    de_outra = await a.cliente.get(url, params={"conversa_id": str(uuid4())}, headers=a.cookie_a)
    assert de_outra.json()["total"] == 0
    pagina_2 = (await a.cliente.get(url, params={"pagina": 2}, headers=a.cookie_a)).json()
    assert pagina_2["itens"] == [] and pagina_2["total"] == 2
    invalida = await a.cliente.get(url, params={"situacao": "qualquer"}, headers=a.cookie_a)
    assert invalida.status_code == 422


async def test_listar_so_mostra_a_propria_loja_e_admin_le(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    await a.apontar()
    da_b = await a.cliente.get(f"/lojas/{a.loja_b}/apontamentos", headers=a.cookie_b)
    assert da_b.json()["total"] == 0
    proibido = await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_b)
    assert proibido.status_code == 403
    admin = await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_admin)
    assert admin.status_code == 200 and admin.json()["total"] == 1


async def test_a_mesma_mensagem_apontada_duas_vezes_gera_dois(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    um = await a.apontar("um")
    dois = await a.apontar("dois")
    assert um != dois
    lista = await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_a)
    assert lista.json()["total"] == 2


async def test_criar_editar_e_listar_trazem_o_lead_da_conversa(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    url = f"/lojas/{a.loja_a}/apontamentos"

    criado = await a.cliente.post(
        url, json={"mensagem_id": str(a.msg_ia), "correcao": "certo"}, headers=a.cookie_a
    )
    editado = await a.cliente.patch(
        f"{url}/{criado.json()['id']}", json={"correcao": "outra"}, headers=a.cookie_a
    )
    da_loja = await a.cliente.get(url, headers=a.cookie_a)

    assert criado.json()["lead_id"] == str(a.lead_a)
    assert editado.json()["lead_id"] == str(a.lead_a)
    assert da_loja.json()["itens"][0]["lead_id"] == str(a.lead_a)


async def test_conversa_apagada_vem_com_lead_nulo_e_continua_na_lista(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    ap = await a.apontar()
    async with a.factory() as s:
        await s.execute(text("DELETE FROM conversas WHERE id = :id"), {"id": a.conversa_a})
        await s.commit()

    da_loja = (await a.cliente.get(f"/lojas/{a.loja_a}/apontamentos", headers=a.cookie_a)).json()

    [item] = da_loja["itens"]
    assert (item["id"], item["conversa_id"], item["lead_id"]) == (str(ap), None, None)
