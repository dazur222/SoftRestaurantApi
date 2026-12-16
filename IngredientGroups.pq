let
    BaseUrl = "https://odootest.opik.net",
    Response = Web.Contents(
        BaseUrl,
        [
            RelativePath = "api/v1/inventory/groups",
            Headers = [Accept = "application/json"]
        ]
    ),
    Payload = Json.Document(Response),
    Items = Payload[items],
    Groups = Table.FromRecords(
        Items,
        type table [
            idgruposi = nullable text,
            descripcion = nullable text
        ],
        MissingField.UseNull
    )
in
    Groups