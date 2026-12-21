# Products this planning repository serves

<!-- One row per product. "Depends on" lists the products a change here can break: before a slice
     merges, the coordinator names each affected product in one line in the close. -->

| Product | Repository | Path on this machine | Depends on | CI |
| --- | --- | --- | --- | --- |
| PRODUCT_A | gitlab: GROUP/PRODUCT_A | PROJECTS_DIR/PRODUCT_A | PRODUCT_B (API) | GitLab weekly schedule |
| PRODUCT_B | github: USERNAME/PRODUCT_B | PROJECTS_DIR/PRODUCT_B | none | none |

CI rule: products bound for a private GitLab run the weekly scheduled pipeline. Products on the personal GitHub have no CI pipeline. The local gate is the evidence in both cases.
