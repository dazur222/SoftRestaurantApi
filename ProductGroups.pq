let
    BaseUrl = "https://odootest.opik.net",
    Response = Web.Contents(
        BaseUrl,
        [
            RelativePath = "api/v1/catalog/groups",
            Headers = [Accept = "application/json"]
        ]
    ),
    Payload = Json.Document(Response),
    Items = Payload[items],
    Groups = Table.FromRecords(
        Items,
        type table [
            idgrupo = nullable text,
            descripcion = nullable text,
            clasificacion = any,
            prioridad = any,
            product_count = nullable number
        ],
        MissingField.UseNull
    )
in
    Groups