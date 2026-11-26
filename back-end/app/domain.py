from datetime import date
from math import ceil
from typing import Any


OPEN_STATUSES = {"planejada", "liberada", "em_producao"}


def is_open_order(order: dict[str, Any]) -> bool:
    return order["status"] in OPEN_STATUSES


def planned_quantity(quantity: int, minimum_lot: int) -> int:
    return ceil(quantity / minimum_lot) * minimum_lot


def _days_between(start: str, end: str) -> int:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def _needs_for(
    product_id: str,
    quantity: float,
    product_by_id: dict[str, dict[str, Any]],
    material_by_id: dict[str, dict[str, Any]],
    structure_by_product: dict[str, list[dict[str, Any]]],
    stock_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    needs = []
    product = product_by_id.get(product_id)
    for component in structure_by_product.get(product_id, []):
        material_id = component["material"]
        material = material_by_id.get(material_id, {})
        stock = stock_by_id.get(material_id)
        free = (
            stock["quantidade_disponivel"] - stock["quantidade_reservada"]
            if stock
            else 0
        )
        required = (
            quantity
            * component["quantidade"]
            * (1 + (component.get("perda_percentual") or 0) / 100)
        )
        needs.append(
            {
                "materialId": material_id,
                "name": material.get("descricao", material_id),
                "type": material.get("tipo"),
                "unit": material.get("unidade_medida", ""),
                "perUnit": component["quantidade"],
                "loss": component.get("perda_percentual") or 0,
                "required": required,
                "free": free,
                "missing": max(0, required - free),
                "shortage": required > free + 1e-9,
                "raw": component,
            }
        )
    return needs


def build_model(db: dict[str, Any]) -> dict[str, Any]:
    reference_date = db["configuracao"].get("data_referencia")
    material_by_id = {item["codigo"]: item for item in db["materiais"]}
    stock_by_id = {item["material"]: item for item in db["estoque"]}
    resource_by_id = {item["codigo"]: item for item in db["recursos"]}
    structure_by_product = {item["produto"]: item["componentes"] for item in db["estrutura"]}
    request_by_id = {item["numero"]: item for item in db["pedidos"]}

    products = []
    for item in db["produtos"]:
        route = []
        for stage in sorted(item["roteiro"], key=lambda row: row["sequencia"]):
            resource = resource_by_id.get(stage["recurso"])
            route.append(
                {
                    "sequence": stage["sequencia"],
                    "resourceId": stage["recurso"],
                    "resourceName": resource.get("descricao", stage["recurso"]) if resource else stage["recurso"],
                    "resourceStatus": resource.get("status", "inativo") if resource else "inativo",
                    "minutes": stage["tempo_unitario_min"],
                }
            )
        bom = [
            {
                "materialId": component["material"],
                "name": material_by_id.get(component["material"], {}).get(
                    "descricao", component["material"]
                ),
                "type": material_by_id.get(component["material"], {}).get("tipo"),
                "unit": material_by_id.get(component["material"], {}).get(
                    "unidade_medida", ""
                ),
                "perUnit": component["quantidade"],
                "loss": component.get("perda_percentual") or 0,
                "raw": component,
            }
            for component in structure_by_product.get(item["codigo"], [])
        ]
        products.append(
            {
                "id": item["codigo"],
                "name": item["descricao"],
                "unit": item["unidade_medida"],
                "minimumLot": item["lote_minimo"],
                "active": item["ativo"],
                "line": item.get("linha_producao"),
                "route": route,
                "bom": bom,
                "unitMinutes": sum(stage["minutes"] for stage in route),
                "blockedStages": [
                    stage for stage in route if stage["resourceStatus"] != "disponivel"
                ],
            }
        )
    product_by_id = {item["id"]: item for item in products}

    inventory = []
    for stock in db["estoque"]:
        material = material_by_id.get(stock["material"], {})
        used_by = [
            entry["produto"]
            for entry in db["estrutura"]
            if any(
                component["material"] == stock["material"]
                for component in entry["componentes"]
            )
        ]
        inventory.append(
            {
                "id": stock["material"],
                "name": material.get("descricao", stock["material"]),
                "type": material.get("tipo"),
                "unit": material.get("unidade_medida", ""),
                "leadTime": material.get("prazo_reposicao_dias"),
                "available": stock["quantidade_disponivel"],
                "reserved": stock["quantidade_reservada"],
                "free": stock["quantidade_disponivel"] - stock["quantidade_reservada"],
                "minimum": stock["estoque_minimo"],
                "updatedAt": stock["data_atualizacao"],
                "belowMinimum": stock["quantidade_disponivel"] < stock["estoque_minimo"],
                "empty": stock["quantidade_disponivel"] == 0,
                "usedBy": used_by,
            }
        )

    order_models = []
    for order in db["ordens"]:
        product = product_by_id.get(order["produto"])
        request = request_by_id.get(order.get("pedido"))
        open_order = is_open_order(order)
        remaining = max(
            0, order["quantidade_planejada"] - order["quantidade_produzida"]
        )
        progress = (
            min(1, order["quantidade_produzida"] / order["quantidade_planejada"])
            if order["quantidade_planejada"]
            else 0
        )
        blocked_stages = product.get("blockedStages", []) if open_order and product else []
        order_models.append(
            {
                "id": order["numero"],
                "raw": order,
                "productId": order["produto"],
                "productName": product["name"] if product else order["produto"],
                "line": product.get("line") if product else None,
                "requestId": order.get("pedido"),
                "client": request.get("cliente") if request else None,
                "deliveryDate": request.get("data_entrega") if request else None,
                "priority": order["prioridade"],
                "sequence": order["sequencia_programacao"],
                "planned": order["quantidade_planejada"],
                "produced": order["quantidade_produzida"],
                "remaining": remaining,
                "progress": progress,
                "issuedAt": order["data_emissao"],
                "startDate": order["data_inicio_prevista"],
                "endDate": order["data_fim_prevista"],
                "finishedAt": order.get("data_conclusao"),
                "status": order["status"],
                "note": order.get("observacao"),
                "open": open_order,
                "late": bool(
                    open_order
                    and reference_date
                    and order["data_fim_prevista"] < reference_date
                ),
                "dueRisk": bool(
                    open_order
                    and request
                    and order["data_fim_prevista"] > request["data_entrega"]
                ),
                "blockedStages": blocked_stages,
                "daysToEnd": (
                    _days_between(reference_date, order["data_fim_prevista"])
                    if reference_date
                    else None
                ),
                "route": product.get("route", []) if product else [],
                "needs": _needs_for(
                    order["produto"],
                    order["quantidade_planejada"],
                    product_by_id,
                    material_by_id,
                    structure_by_product,
                    stock_by_id,
                ),
                "remainingMinutesByResource": {
                    stage["resourceId"]: remaining * stage["minutes"] if open_order else 0
                    for stage in (product.get("route", []) if product else [])
                },
            }
        )

    order_by_id = {item["id"]: item for item in order_models}
    open_orders = sorted(
        (item for item in order_models if item["open"]),
        key=lambda item: item["sequence"],
    )
    for position, order in enumerate(open_orders, start=1):
        order["position"] = position

    requests = []
    for request in db["pedidos"]:
        product = product_by_id.get(request["produto"])
        quantity = planned_quantity(
            request["quantidade"], product["minimumLot"] if product else 1
        )
        needs = _needs_for(
            request["produto"],
            quantity,
            product_by_id,
            material_by_id,
            structure_by_product,
            stock_by_id,
        )
        linked_orders = [
            order for order in order_models if order["requestId"] == request["numero"]
        ]
        pending = request["status"] == "pendente"
        requests.append(
            {
                "id": request["numero"],
                "raw": request,
                "client": request["cliente"],
                "productId": request["produto"],
                "productName": product["name"] if product else request["produto"],
                "line": product.get("line") if product else None,
                "quantity": request["quantidade"],
                "plannedQuantity": quantity,
                "minimumLot": product["minimumLot"] if product else 1,
                "orderedAt": request["data_pedido"],
                "deliveryDate": request["data_entrega"],
                "daysToDelivery": (
                    _days_between(reference_date, request["data_entrega"])
                    if reference_date
                    else None
                ),
                "priority": request["prioridade"],
                "status": request["status"],
                "pending": pending,
                "needs": needs,
                "shortages": [need for need in needs if need["shortage"]],
                "fulfillable": not any(need["shortage"] for need in needs),
                "linkedOrders": linked_orders,
                "blockedStages": product.get("blockedStages", []) if product else [],
                "routeMinutes": (product.get("unitMinutes", 0) if product else 0) * quantity,
                "route": product.get("route", []) if product else [],
            }
        )

    resources = []
    for resource in db["recursos"]:
        load_by_line: dict[str, float] = {}
        load_minutes = 0
        waiting_orders = []
        for order in open_orders:
            minutes = order["remainingMinutesByResource"].get(resource["codigo"], 0)
            load_minutes += minutes
            if minutes:
                waiting_orders.append(order)
                if order["line"]:
                    load_by_line[order["line"]] = load_by_line.get(order["line"], 0) + minutes
        daily_minutes = resource["capacidade_horas_dia"] * 60
        resources.append(
            {
                "id": resource["codigo"],
                "name": resource["descricao"],
                "type": resource["tipo"],
                "status": resource["status"],
                "available": resource["status"] == "disponivel",
                "line": resource.get("linha_producao", "ambas"),
                "capacityHours": resource["capacidade_horas_dia"],
                "loadMinutes": load_minutes,
                "loadByLine": load_by_line,
                "loadDays": load_minutes / daily_minutes if daily_minutes else 0,
                "waitingOrders": waiting_orders,
                "productCount": sum(
                    any(stage["resourceId"] == resource["codigo"] for stage in product["route"])
                    for product in products
                ),
            }
        )

    alerts = []
    for request in requests:
        if request["pending"] and not request["fulfillable"]:
            missing = " · ".join(
                f'{need["name"]}: faltam {need["missing"]:g} {need["unit"]}'.strip()
                for need in request["shortages"]
            )
            alerts.append(
                {
                    "id": f'shortage-{request["id"]}',
                    "tone": "danger",
                    "kind": "Falta de material",
                    "title": f'{request["id"]} · {request["productName"]}',
                    "text": missing,
                    "target": {"page": "pedido", "id": request["id"]},
                    "line": request["line"],
                }
            )
    for order in open_orders:
        if order["late"]:
            alerts.append(
                {
                    "id": f'late-{order["id"]}',
                    "tone": "danger",
                    "kind": "Ordem atrasada",
                    "title": f'{order["id"]} · {order["productName"]}',
                    "text": (
                        f'Fim previsto em {order["endDate"]} · '
                        f'{abs(order["daysToEnd"])} dia(s) de atraso · '
                        f'{order["remaining"]} unidade(s) a produzir'
                    ),
                    "target": {"page": "ordem", "id": order["id"]},
                    "line": order["line"],
                }
            )
        if order["dueRisk"]:
            alerts.append(
                {
                    "id": f'due-{order["id"]}',
                    "tone": "warning",
                    "kind": "Prazo do pedido",
                    "title": f'{order["id"]} · {order["requestId"]}',
                    "text": "O fim previsto da ordem é posterior à entrega prometida ao cliente.",
                    "target": {"page": "ordem", "id": order["id"]},
                    "line": order["line"],
                }
            )
        if order["blockedStages"] and not order["late"]:
            names = ", ".join(
                stage["resourceName"].lower() for stage in order["blockedStages"]
            )
            alerts.append(
                {
                    "id": f'blocked-{order["id"]}',
                    "tone": "warning",
                    "kind": "Recurso indisponível",
                    "title": f'{order["id"]} · {order["productName"]}',
                    "text": f"Depende de {names}, que está em manutenção.",
                    "target": {"page": "ordem", "id": order["id"]},
                    "line": order["line"],
                }
            )
    for item in inventory:
        if item["belowMinimum"]:
            alerts.append(
                {
                    "id": f'stock-{item["id"]}',
                    "tone": "warning",
                    "kind": "Estoque abaixo do mínimo",
                    "title": item["name"],
                    "text": (
                        f'{item["available"]:g} {item["unit"]} em estoque para mínimo '
                        f'{item["minimum"]:g} {item["unit"]}'
                    ).strip(),
                    "target": {"page": "estoque"},
                    "line": None,
                }
            )

    return {
        "referenceDate": reference_date,
        "products": products,
        "inventory": inventory,
        "orders": order_models,
        "openOrders": open_orders,
        "requests": requests,
        "resources": resources,
        "alerts": alerts,
    }
