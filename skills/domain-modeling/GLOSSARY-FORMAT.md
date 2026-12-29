# GLOSSARY.md format

```md
# {Context name}

{One or two sentences on this context and its purpose.}

## Language

**Invoice**:
_Aliases_: Inv
A request for payment sent to a customer after delivery.
_Avoid_: Bill, payment request
```

- Pick the best of several words for a concept, and list the others under `_Avoid_`.
- List under `_Aliases_` the short forms and spellings the project uses freely for the term.
- Give each name to one term only.
- Define the term in one or two sentences, by its nature.
- Include only terms specific to the project: a timeout is general programming.

## Several contexts

```md
# Glossary map

## Contexts

- [Ordering](./src/ordering/GLOSSARY.md): receives and tracks customer orders

## Relationships

- **Ordering → Billing**: Ordering emits `OrderPlaced` events; Billing turns them into invoices
```
