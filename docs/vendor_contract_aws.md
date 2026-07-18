# Master Vendor Service Agreement - Amazon Web Services (AWS) Infrastructure

## 1. Contract Overview and Scope
This document outlines the standard Service Level Agreement (SLA) and payment terms between METRO Pakistan (The Client) and Amazon Web Services (AWS) (The Vendor) for cloud computing, data storage, and network infrastructure services. This contract covers the Asia Pacific region deployments, specifically supporting METRO's FinTech transaction processing, inventory databases, and internal API gateways. 

## 2. Invoicing and Payment Terms
AWS invoices are generated dynamically based on metered usage and are issued on a monthly recurring schedule on the 1st of every month. The standard corporate payment term is Net-30, meaning all invoices must be cleared and funds transferred within 30 days of the invoice issuance date. Payments are to be made exclusively via SWIFT wire transfer to the AWS designated corporate account in USD. METRO Pakistan's Accounts Payable department requires all AWS invoices to clearly list distinct line items for EC2 (Elastic Compute Cloud) Instances, S3 (Simple Storage Service) Data Transfer, and RDS (Relational Database Service) usage. 

## 3. Mathematical Validation and Auditing
Total calculated charges across all AWS regions must match the listed grand total on the PDF invoice. If the internal native Python sum of the EC2, S3, and RDS line items deviates from the grand total by more than $0.01, the invoice validation flag will fail. Failed invoices trigger an automatic hold on payment and require an AWS billing representative to manually review the metered logs with METRO Pakistan's DevOps lead.

## 4. Service Level Agreements (SLA) and Penalties
AWS guarantees a 99.99% uptime for core EC2 and RDS services. In the event of a documented service outage exceeding 4 hours in a single billing cycle, METRO Pakistan is entitled to a 5% service credit. This credit cannot be redeemed for cash but must be automatically applied as a deduction against the following month's generated invoice. Prolonged outages exceeding 24 hours grant METRO Pakistan the right to terminate the agreement without early cancellation penalties.

## 5. Data Privacy and Compliance
AWS agrees to act solely as a Data Processor. All METRO Pakistan customer financial data, including transaction hashes and vendor payment records stored in S3 and RDS, must be encrypted at rest using AES-256 standards. AWS is prohibited from transferring this data outside of the agreed-upon geographic zones without explicit, written consent from METRO Pakistan's Chief Information Security Officer (CISO).