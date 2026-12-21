"""Ferramenta `registrar_interesse`."""

from __future__ import annotations

import unicodedata
from dataclasses import replace
from decimal import Decimal
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta, RecusaDeNegocio
from app.application.agente.estado import EstadoAtendimento
from app.application.estoque import EstoqueIndisponivel
from app.application.llm import DefinicaoFerramenta
from app.domain.catalogo import inferir_marca
from app.domain.escolha import Parecido, cita_modelo
from app.domain.estoque import (
    Condicao,
    ModeloForaDoEstoque,
    resolver_modelo,
)
from app.domain.ficha import Ficha, InteresseInformado, pendencias
from app.domain.preferencia import CampoPreferencia, campos_de, sem_preferencia_em
from app.domain.recomendacao import aparelhos_do_cliente, parse_orcamento, sem_limite
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

from ._comum import (
    _TEXTOS_PENDENCIA,
    Ferramenta,
    _capacidade_opcional,
    _condicao_esquema,
    _condicao_opcional,
    _modelo_da_loja,
    _modelos_em_estoque,
    _nome_exibicao,
    _objeto,
    _Saida,
    _texto_obrigatorio,
    _texto_opcional,
    _txt,
)
from .prova_escolha import (
    escolha_do_turno,
    instrucao_nao_registrado,
    provar_interesse,
)


def faltas_da_ficha(ficha: Ficha) -> dict[str, Any]:
    """O que falta na ficha, como fato (sem a pergunta: ela vem do objetivo do turno)."""
    return {"faltam": [_TEXTOS_PENDENCIA[p][0] for p in pendencias(ficha)]}


def _aplicar_interesse(
    ficha: Ficha,
    modelo: ModeloAparelho,
    capacidade: Capacidade | None,
    cor: str | None,
    condicao: Condicao | None = None,
    sem_preferencia: frozenset[CampoPreferencia] | None = None,
) -> tuple[Ficha, bool]:
    """Atualiza o interesse; se algo mudou, a confirmacao do item cai. Devolve (ficha, mudou).

    `sem_preferencia` None mantem o que a ficha ja tinha (se o modelo e o mesmo). Campo que
    ACABOU de ficar "tanto faz" esquece o valor antigo (cor/capacidade) da ficha.
    """
    atual = ficha.interesse
    mesmo_modelo = atual.modelo == modelo
    antes = atual.sem_preferencia if mesmo_modelo else frozenset()
    prefs = antes if sem_preferencia is None else sem_preferencia
    if condicao is not None:
        prefs = prefs - {CampoPreferencia.CONDICAO}  # o que ele escolheu vence o "tanto faz"
    novas = prefs - antes
    nova_cap = capacidade or (
        atual.capacidade if mesmo_modelo and CampoPreferencia.CAPACIDADE not in novas else None
    )
    nova_cor = cor or (atual.cor if mesmo_modelo and CampoPreferencia.COR not in novas else None)
    nova_cond = condicao or (
        atual.condicao if mesmo_modelo and CampoPreferencia.CONDICAO not in novas else None
    )
    mudou = (modelo, nova_cap, nova_cor, nova_cond, prefs) != (
        atual.modelo,
        atual.capacidade,
        atual.cor,
        atual.condicao,
        atual.sem_preferencia,
    )
    campos: dict[str, Any] = {
        "modelo": modelo,
        "capacidade": nova_cap,
        "cor": nova_cor,
        "condicao": nova_cond,
        "sem_preferencia": prefs,
    }
    if mudou:
        campos["sku_estoque_confirmado"] = None
    return ficha.com_interesse(**campos), mudou


# --- "tanto faz" ----------------------------------------------------------------------------


def _campos_da_entrada(entrada: dict[str, Any]) -> frozenset[CampoPreferencia]:
    valor = entrada.get("sem_preferencia")
    if valor is None:
        return frozenset()
    if isinstance(valor, str):
        valor = [valor]
    if not isinstance(valor, list) or not all(isinstance(v, str) for v in valor):
        raise ErroFerramenta("O campo 'sem_preferencia' deve ser uma lista como ['cor'] ou null.")
    try:
        return campos_de(valor)
    except ValueError:
        raise ErroFerramenta(
            f"Campo inválido em sem_preferencia: {valor!r}. "
            "Use 'cor', 'capacidade' (ou 'armazenamento'), 'condicao' e 'bateria'."
        ) from None


def _campo_da_ultima_pergunta(
    atual: InteresseInformado, capacidade: Capacidade | None, cor: str | None
) -> CampoPreferencia | None:
    """O campo que a IA perguntou por ultimo, pelo que falta na ficha: capacidade, depois cor."""
    if (capacidade or atual.capacidade) is None and (
        CampoPreferencia.CAPACIDADE not in atual.sem_preferencia
    ):
        return CampoPreferencia.CAPACIDADE
    if (
        (cor or atual.cor) is None
        and CampoPreferencia.COR not in atual.sem_preferencia
        and atual.sku_estoque_confirmado is None
    ):
        return CampoPreferencia.COR
    return None


def _campos_da_fala(
    fala: str | None,
    atual: InteresseInformado,
    capacidade: Capacidade | None,
    cor: str | None,
    solto: bool = True,
) -> frozenset[CampoPreferencia]:
    """Reforco do codigo: o cliente disse "tanto faz" e o modelo nao registrou.

    Vale para o campo que a frase cita ("tanto faz a bateria") e para o da ultima pergunta
    ("tanto faz" solto, se `solto`); "tanto faz o preco" nao conta para nenhum.
    """
    if not fala:
        return frozenset()
    achados = {c for c in CampoPreferencia if sem_preferencia_em(fala, c, citando=True)}
    ultimo = _campo_da_ultima_pergunta(atual, capacidade, cor) if solto else None
    if ultimo is not None and sem_preferencia_em(fala, ultimo):
        achados.add(ultimo)
    return frozenset(achados)


def preferencias_do_turno(
    entrada: dict[str, Any],
    ficha: Ficha,
    ctx: ContextoFerramentas,
    modelo: ModeloAparelho,
    capacidade: Capacidade | None,
    cor: str | None,
    bateria_minima: int | None = None,
    *,
    so_com_a_fala: bool = False,
) -> frozenset[CampoPreferencia]:
    """Campos "tanto faz" deste turno: os da ficha + os do modelo + os que o codigo achou na fala.

    `capacidade`, `cor` e `bateria_minima` sao os valores EXPLICITOS da chamada: o que o cliente
    ou o modelo escolheu de fato vence o "tanto faz".

    `so_com_a_fala` (spec 069): com fala, o "tanto faz" que a IA mandou so vale se a fala mostra
    (caso real de 2026-12-19: "quais tem disponivel?" virou "tanto faz" da cor); sem fala (eval,
    teste), como antes. O `registrar_interesse` liga; o `consultar_estoque` faz o mesmo filtro do
    lado dele (`_tanto_faz_provado`, em estoque.py).
    """
    atual = ficha.interesse if ficha.interesse.modelo == modelo else InteresseInformado()
    da_entrada = _campos_da_entrada(entrada)
    fala = ctx.fala_do_cliente
    entrada_provada = (
        da_entrada
        if fala is None or not so_com_a_fala
        else {c for c in da_entrada if sem_preferencia_em(fala, c)}
    )
    # o "tanto faz" solto so e atribuido pelo codigo quando o modelo nao disse de que campo era
    # (spec 037: com a condicao no meio, ele atribuiria a cor a um "tanto faz" da condicao)
    da_fala = _campos_da_fala(ctx.fala_do_cliente, atual, capacidade, cor, solto=not da_entrada)
    prefs = {*atual.sem_preferencia, *entrada_provada, *da_fala}
    if capacidade is not None:
        prefs.discard(CampoPreferencia.CAPACIDADE)
    if cor is not None:
        prefs.discard(CampoPreferencia.COR)
    if bateria_minima is not None:
        prefs.discard(CampoPreferencia.BATERIA)
    return frozenset(prefs)


_SO_DO_CODIGO = frozenset({CampoPreferencia.DATA_COMPRA})


def sem_preferencia_esquema() -> dict[str, Any]:
    return {
        "type": ["array", "null"],
        "items": {
            "type": "string",
            # a data da compra e detectada pelo codigo na fala (spec 023): nao vai ao modelo; a
            # condicao (spec 037) vai, e o gancho `repeticao` grava a que o cliente ignorou
            "enum": [c.value for c in CampoPreferencia if c not in _SO_DO_CODIGO],
        },
        "description": (
            "Campos que o cliente deixou a seu critério ('tanto faz', 'qualquer uma', 'não "
            "importa'): 'cor', 'capacidade' (armazenamento), 'condicao' (novo ou seminovo) e/ou "
            "'bateria'. O sistema escolhe; "
            "o campo já está resolvido. null se ele não disse isso."
        ),
    }


# --- orcamento e uso ------------------------------------------------------------------------

_USO_MAX = 120


def orcamento_da_entrada(entrada: dict[str, Any]) -> tuple[bool, Dinheiro | None]:
    """(informado, valor): `informado=False` mantem o da ficha; 'sem limite' = (True, None)."""
    valor = entrada.get("orcamento_max")
    if valor is None:
        return False, None
    erro = ErroFerramenta(
        "O campo 'orcamento_max' deve ser o valor máximo que o cliente falou, como 'R$ 2.500' "
        "ou '2,5 mil' (ou 'sem limite' se ele disse que pode passar), ou null."
    )
    if isinstance(valor, bool) or not isinstance(valor, str | int | float):
        raise erro
    if isinstance(valor, str):
        if not valor.strip():
            return False, None
        if sem_limite(valor):
            return True, None
        texto = valor
    else:
        texto = str(valor)
    try:
        return True, parse_orcamento(texto)
    except ValueError:
        raise erro from None


def uso_da_entrada(entrada: dict[str, Any]) -> str | None:
    texto = _texto_opcional(entrada, "uso")
    return None if texto is None else texto[:_USO_MAX]


def com_orcamento_e_uso(ficha: Ficha, entrada: dict[str, Any]) -> Ficha:
    """Grava na ficha o orcamento e o uso que o cliente falou neste turno (null mantem o antigo)."""
    campos: dict[str, Any] = {}
    informado, orcamento = orcamento_da_entrada(entrada)
    if informado:
        campos["orcamento_max"] = orcamento
    uso = uso_da_entrada(entrada)
    if uso is not None:
        campos["uso"] = uso
    return ficha.com(**campos) if campos else ficha


def orcamento_esquema() -> dict[str, Any]:
    return {
        "type": ["string", "number", "null"],
        "description": (
            "Valor máximo que o cliente quer gastar, como ele disse ('até 2.500', '2,5 mil'). "
            "'sem limite' se ele disser que pode passar do orçamento; null se não falou."
        ),
    }


def uso_esquema() -> dict[str, Any]:
    return _txt(
        "Para que ele vai usar o aparelho (fotos, trabalho, jogos, presente...), com as palavras "
        "dele; null se não disse."
    )


# --- handlers -------------------------------------------------------------------------------


async def _nao_tem_o_modelo(
    texto_modelo: str, estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """Modelo que a loja nao trabalha: nao e erro. Nada entra na ficha; a IA oferece o equivalente.

    Mesma resposta do `consultar_estoque` (`nao_tem`, ate 3 equivalentes e a instrucao).
    """
    from .estoque import _nao_tem  # estoque importa deste modulo

    pedido = ModeloAparelho.de(texto_modelo, inferir_marca(texto_modelo) or "Outra")
    fatos, passo = await _nao_tem(pedido, texto_modelo, ctx, estado.ficha.interesse.modelo)
    return _Saida({"status": "nao_tem", **fatos}, estado, passo)


_MARCAS_NO_NOME = frozenset({"apple", "samsung", "xiaomi", "motorola", "realme", "oppo", "google"})


def _termos(nome: str) -> list[str]:
    """Os termos do nome do modelo, sem acento e sem o nome da marca ("samsung galaxy s23")."""
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return [t for t in sem_acento.split() if t not in _MARCAS_NO_NOME]


def _e_o_aparelho_dele(modelo: ModeloAparelho, estado: EstadoAtendimento, fala: str | None) -> bool:
    """O modelo e o do usado ja registrado ou o que o cliente disse ter na fala do turno?"""
    if estado.ficha.usado.modelo == modelo:
        return True
    termos = _termos(modelo.nome)
    return bool(fala) and any(_termos(a) == termos for a in aparelhos_do_cliente(fala or ""))


def _preco(valor: Decimal) -> str:
    return str(Dinheiro(valor))


async def _precos_do_modelo(modelo: str, ctx: ContextoFerramentas) -> list[Decimal] | None:
    """Os precos a vista (sem repetir, do menor ao maior) do modelo, so o que tem unidade; None
    se o estoque nao respondeu."""
    # import local: o `estoque` importa deste modulo (o preco a vista e o mesmo que o cliente ve)
    from .estoque import com_preco_a_vista

    try:
        itens = await ctx.estoque.buscar(ctx.loja_id, ModeloAparelho.de(modelo))
    except EstoqueIndisponivel:
        return None
    itens = await com_preco_a_vista(ctx, itens)
    alvo = modelo.lower()
    return sorted(
        {i.preco_pix.valor for i in itens if i.disponivel and i.modelo.nome.lower() == alvo}
    )


async def _recusar_parecido(parecido: Parecido, ctx: ContextoFerramentas) -> RecusaDeNegocio:
    """O cliente disse "iPhone 16" e a IA tinha recomendado o "iPhone 16e": nao e o mesmo
    aparelho; a IA pergunta qual dos dois ele quer, com o preco de cada um (spec 069)."""
    oferecido = parecido.oferecido
    do_oferecido = f"{oferecido.modelo} ({_preco(oferecido.preco_pix)} no Pix)"
    precos = await _precos_do_modelo(parecido.citado, ctx)
    if precos is None:
        do_citado = f"o preço do {parecido.citado} você vê no consultar_estoque"
    elif precos:
        a_partir = "a partir de " if len(precos) > 1 else ""
        do_citado = f"o {parecido.citado} custa {a_partir}{_preco(precos[0])} no Pix"
    else:
        do_citado = f"a loja não tem o {parecido.citado} no estoque"
    return RecusaDeNegocio(
        f"O cliente disse '{parecido.citado}', mas o aparelho que você recomendou foi o "
        f"{do_oferecido}; {do_citado}. São modelos diferentes: não registre nenhum dos dois. "
        f"Ele precisa dizer qual dos dois quer: mostre os dois, com o preço de cada um."
    )


def _ja_perguntou_qual_dos_dois(parecido: Parecido, estado: EstadoAtendimento) -> bool:
    """A recusa do modelo parecido vale uma vez: o citado ja e o da ficha, ou a ultima resposta da
    IA ja citou os dois modelos (a pergunta "qual dos dois" foi feita e o cliente respondeu)."""
    atual = estado.ficha.interesse.modelo
    if atual is not None and atual.nome == parecido.citado:
        return True
    ultima = estado.ultima_resposta_ia or ""
    return cita_modelo(ultima, parecido.citado) and cita_modelo(ultima, parecido.oferecido.modelo)


async def _registrar_interesse(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    texto_modelo = _texto_obrigatorio(entrada, "modelo")
    escolha = escolha_do_turno(estado, ctx)
    if isinstance(escolha, Parecido) and not _ja_perguntou_qual_dos_dois(escolha, estado):
        raise await _recusar_parecido(escolha, ctx)
    resolucao = resolver_modelo(texto_modelo, await _modelos_em_estoque(ctx))
    if isinstance(resolucao, ModeloForaDoEstoque):
        return await _nao_tem_o_modelo(texto_modelo, estado, ctx)
    modelo = await _modelo_da_loja(texto_modelo, ctx)  # ambiguo: levanta o erro com as opcoes
    if _e_o_aparelho_dele(modelo, estado, ctx.fala_do_cliente):
        raise ErroFerramenta(
            f"O {_nome_exibicao(modelo)} é o aparelho que o cliente já tem (o da troca), não o "
            "que ele quer comprar: esse é o aparelho dele; registre como usado "
            "(registrar_usado). Ainda não se sabe qual aparelho ele quer comprar."
        )
    capacidade = _capacidade_opcional(entrada)
    cor = _texto_opcional(entrada, "cor")
    condicao = _condicao_opcional(entrada)
    provado = provar_interesse(modelo, capacidade, condicao, cor, estado, ctx)
    if provado.modelo is None:  # o cliente nao escolheu o aparelho: so orcamento e uso entram
        ficha = com_orcamento_e_uso(estado.ficha, entrada)
        conteudo: dict[str, Any] = {"status": "ok", **faltas_da_ficha(ficha)}
        conteudo["nao_registrado"] = list(provado.nao_registrado)
        conteudo["instrucao"] = instrucao_nao_registrado(provado.nao_registrado)
        return _Saida(conteudo, replace(estado, ficha=ficha))
    capacidade, cor, condicao = provado.capacidade, provado.cor, provado.condicao
    prefs = preferencias_do_turno(
        entrada, estado.ficha, ctx, modelo, capacidade, cor, so_com_a_fala=True
    )
    ficha, mudou = _aplicar_interesse(estado.ficha, modelo, capacidade, cor, condicao, prefs)
    ficha = com_orcamento_e_uso(ficha, entrada)
    novo = replace(estado, ficha=ficha, estoque_consultado=estado.estoque_consultado and not mudou)
    conteudo = {"status": "ok", **faltas_da_ficha(ficha)}
    if provado.nao_registrado:
        conteudo["nao_registrado"] = list(provado.nao_registrado)
        conteudo["instrucao"] = instrucao_nao_registrado(provado.nao_registrado)
    if novo.ficha.interesse.sku_estoque_confirmado is None:
        conteudo["proximo_passo"] = "Chame consultar_estoque para ver as opções disponíveis."
    return _Saida(conteudo, novo)


_DEF_REGISTRAR_INTERESSE = DefinicaoFerramenta(
    nome="registrar_interesse",
    descricao=(
        "Registra na ficha o aparelho que o cliente quer comprar. Chame assim que o cliente "
        "disser o modelo (capacidade e cor quando souber; use null no que ainda não foi dito). "
        "Aceita iPhones e os modelos de outras marcas que a loja tem no estoque; se não "
        "reconhecer ou houver mais de um modelo possível, devolve erro com as opções. "
        "Se o cliente disser 'tanto faz' para a cor, a capacidade, a condição ou a bateria, "
        "passe o campo em sem_preferencia (ex.: ['cor']) em vez de tratar o assunto de novo. "
        "Se ele disser quanto quer gastar (orcamento_max) ou para que vai usar (uso: fotos, "
        "trabalho, jogos, presente...), registre aqui; a busca passa a respeitar o orçamento. "
        "Depois chame consultar_estoque."
    ),
    esquema_json=_objeto(
        {
            "modelo": _txt(
                "Marca e modelo desejados, ex.: 'iPhone 16 Pro' ou 'Galaxy S24'.", nulo=False
            ),
            "capacidade": _txt("Capacidade, ex.: '128GB'; null se não informada."),
            "cor": _txt("Cor desejada; null se não informada."),
            "condicao": _condicao_esquema(),
            "sem_preferencia": sem_preferencia_esquema(),
            "orcamento_max": orcamento_esquema(),
            "uso": uso_esquema(),
        }
    ),
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_REGISTRAR_INTERESSE, _registrar_interesse),
]
