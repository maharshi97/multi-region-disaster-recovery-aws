from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
import os

def create_linkedin_post():
    doc = Document()
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Calibri'
    font.size = Pt(11)

    # Title
    heading = doc.add_heading('LinkedIn Post — Multi-Region Disaster Recovery Infrastructure', level=1)
    heading.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT
    for run in heading.runs:
        run.font.color.rgb = RGBColor(0, 51, 102)

    doc.add_paragraph('')

    # Hook
    hook = doc.add_heading('POST CONTENT', level=2)
    doc.add_paragraph('')

    post_text = doc.add_paragraph()
    post_text.paragraph_format.line_spacing = Pt(16)

    content = """What happens when your payment system goes down and you're losing $50,000 per minute?
You build infrastructure that fixes itself. Here's how I did it. 👇

As someone transitioning from IT Infrastructure Support to DevOps/Cloud Engineering, I wanted to tackle one of the hardest problems in distributed systems — multi-region disaster recovery for financial workloads.

𝗧𝗵𝗲 𝗣𝗿𝗼𝗯𝗹𝗲𝗺: A fintech platform processing 10,000 transactions/second needs 99.99% uptime. That's less than 52 minutes of downtime per YEAR. A single region AWS outage can last hours.

𝗪𝗵𝗮𝘁 𝗜 𝗕𝘂𝗶𝗹𝘁:
→ Active-passive infrastructure across 3 AWS regions (us-east-1, us-west-2, eu-west-1)
→ Aurora Global Database with < 1 second cross-region replication
→ Automated failover via Route53 + Lambda + SNS — zero human intervention
→ Complete IaC with Terraform managing all 3 regions from a single state
→ Kubernetes deployments with topology-aware scheduling across AZs
→ CI/CD pipeline that deploys sequentially: primary → secondary → tertiary with smoke tests

𝗧𝗵𝗲 𝗖𝗵𝗮𝗹𝗹𝗲𝗻𝗴𝗲𝘀:
1. Aurora Global Database promotion is irreversible — I built a failback procedure that creates a new global cluster from the promoted secondary
2. DNS propagation delays — solved with 60s TTL and CloudFront caching at edge
3. Idempotency during failover — clients retry transactions, so every request uses an idempotency key to prevent duplicate charges
4. Testing DR without impacting production — automated weekly DR drills that safely validate the entire failover chain

𝗞𝗲𝘆 𝗟𝗲𝗮𝗿𝗻𝗶𝗻𝗴𝘀:
• RTO < 5 minutes and RPO < 1 minute are achievable with the right architecture
• Active-passive saves ~40% cost vs active-active while meeting 99.99% SLA
• Automated DR drills are non-negotiable — untested failover is not failover
• SLO-based alerting (error rates, latency percentiles) catches issues faster than infrastructure metrics
• Storage-level replication (Aurora) beats logical replication for cross-region RPO

This is Day 2 of my 60-day DevOps/Cloud/SRE project challenge where I'm building production-grade infrastructure projects daily.

Full implementation with Terraform, Kubernetes manifests, CI/CD pipelines, monitoring, and runbooks:
GitHub: https://github.com/maharshi97/multi-region-disaster-recovery-aws

What's your approach to multi-region disaster recovery? Drop your thoughts below 👇

#DevOps #CloudEngineering #SRE #AWS #Kubernetes #Terraform #DisasterRecovery #HighAvailability #MultiRegion #AuroraGlobalDatabase #Route53 #InfrastructureAsCode #GitOps #CloudNative #FinTech #ContinuousDelivery #SiteReliabilityEngineering"""

    post_text.text = content

    doc.add_paragraph('')
    doc.add_paragraph('')

    # Notes section
    notes_heading = doc.add_heading('NOTES FOR MAHARSHI', level=2)
    for run in notes_heading.runs:
        run.font.color.rgb = RGBColor(180, 0, 0)

    notes = [
        "Attach the architecture diagram from README.md as an image (the Mermaid diagram showing 3-region active-passive setup)",
        "Post between 8-10 AM EST or 5-7 PM EST for maximum reach",
        "Engage with every comment in the first hour — LinkedIn algorithm rewards early engagement",
        "Consider creating a short video walkthrough of the failover process for a follow-up post",
        "Tag relevant connections who work in DevOps or fintech — personal tags boost visibility",
        "Reply to comments with specific technical details to establish expertise",
        "If the post gets traction, follow up in 2-3 days with a 'lessons learned' carousel post"
    ]

    for note in notes:
        p = doc.add_paragraph(f"• {note}")
        p.paragraph_format.space_after = Pt(4)

    doc.add_paragraph('')

    # Image suggestion
    img_heading = doc.add_heading('IMAGE SUGGESTION', level=2)
    img_text = doc.add_paragraph(
        "Screenshot the architecture diagram from the README.md (the Mermaid diagram showing "
        "the 3-region setup with Route53, CloudFront, EKS clusters, and Aurora Global Database). "
        "Use a dark theme for the Mermaid render for better visual impact on LinkedIn's white feed."
    )

    # Save
    script_dir = os.path.dirname(os.path.abspath(__file__))
    output_path = os.path.join(script_dir, 'linkedin-post.docx')
    doc.save(output_path)
    print(f"LinkedIn post saved to: {output_path}")

if __name__ == '__main__':
    create_linkedin_post()
