from decimal import Decimal

from django.core.exceptions import ValidationError

ZERO = Decimal("0")
HUNDRED = Decimal("100")


def calcular(produto, tempo, valor_hora, margem, comissao, indiretos_mensais, capacidade):
    """Return a calculation snapshot using only already-loaded values and Decimal."""
    tempo = Decimal(tempo)
    valor_hora = Decimal(valor_hora)
    margem = Decimal(margem)
    comissao = Decimal(comissao)
    indiretos_mensais = Decimal(indiretos_mensais or ZERO)
    capacidade = Decimal(capacidade) if capacidade not in (None, "") else ZERO

    if margem < ZERO or comissao < ZERO or margem + comissao >= HUNDRED:
        raise ValidationError(
            "Margem + comissão/imposto não pode chegar a 100 %."
        )

    custo_material = sum(
        (
            Decimal(uso["quantidade"]) * Decimal(uso["custo_unitario"])
            for uso in produto
        ),
        ZERO,
    )
    custo_mao_de_obra = tempo * valor_hora
    custo_indireto = (
        indiretos_mensais / capacidade
        if indiretos_mensais > ZERO and capacidade > ZERO
        else ZERO
    )
    custo_unitario = custo_material + custo_mao_de_obra + custo_indireto
    divisor = Decimal("1") - (margem + comissao) / HUNDRED
    preco = custo_unitario / divisor
    return {
        "tempo_producao": tempo,
        "valor_hora": valor_hora,
        "margem_percentual": margem,
        "comissao_percentual": comissao,
        "custo_material": custo_material,
        "custo_mao_de_obra": custo_mao_de_obra,
        "custo_indireto_aplicado": custo_indireto,
        "custo_unitario": custo_unitario,
        "margem_aplicada": preco * margem / HUNDRED,
        "tributos_aplicados": preco * comissao / HUNDRED,
        "preco_sugerido": preco,
    }


def itens_do_calculo(usos):
    """Lista os materiais do cálculo (para o histórico), na mesma base de `calcular`.

    Cada item de `usos` precisa de `quantidade` e `custo_unitario`; os campos
    `material_id`, `material_nome` e `unidade` são usados quando existem.
    """
    itens = []
    for ordem, uso in enumerate(usos):
        quantidade = Decimal(uso["quantidade"])
        custo = Decimal(uso["custo_unitario"])
        itens.append(
            {
                "material_id": uso.get("material_id"),
                "ordem": ordem,
                "material_nome": uso.get("material_nome", ""),
                "unidade": uso.get("unidade", ""),
                "quantidade": quantidade,
                "custo_unitario": custo,
                "subtotal": quantidade * custo,
            }
        )
    return itens
