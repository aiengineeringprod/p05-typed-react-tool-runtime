# Azure deployment (template only)

`main.bicep` defines two Container Apps (API and UI), a user-assigned managed identity, AcrPull on the registry and Cognitive Services User on the Azure OpenAI account. It expects an existing Container Apps environment, registry, Azure OpenAI account and PostgreSQL connection string (`postgresql+asyncpg`, `ssl=require`).

This template was **not deployed or validated with `az bicep build`** in this verification pass.
