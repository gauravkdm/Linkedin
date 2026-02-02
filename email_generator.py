#!/usr/bin/env python3
"""
Email Generator using OpenAI
Generates personalized job application emails based on LinkedIn post data and resumes.
"""

import json
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from typing import Dict, Optional, List
import docx
import PyPDF2
from openai import OpenAI
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class ResumeParser:
    """Parse resume files (PDF and DOCX)."""
    
    @staticmethod
    def extract_text_from_pdf(pdf_path: str) -> str:
        """Extract text from PDF file."""
        try:
            with open(pdf_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                text = ""
                for page in pdf_reader.pages:
                    text += page.extract_text() + "\n"
                return text.strip()
        except Exception as e:
            print(f"Error reading PDF {pdf_path}: {e}")
            return ""
    
    @staticmethod
    def extract_text_from_docx(docx_path: str) -> str:
        """Extract text from DOCX file."""
        try:
            doc = docx.Document(docx_path)
            text = ""
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            return text.strip()
        except Exception as e:
            print(f"Error reading DOCX {docx_path}: {e}")
            return ""
    
    @staticmethod
    def parse_resume(resume_path: str) -> str:
        """Parse resume file (PDF or DOCX)."""
        if resume_path.endswith('.pdf'):
            return ResumeParser.extract_text_from_pdf(resume_path)
        elif resume_path.endswith('.docx'):
            return ResumeParser.extract_text_from_docx(resume_path)
        else:
            print(f"Unsupported file format: {resume_path}")
            return ""


class EmailGenerator:
    """Generate personalized job application emails using OpenAI."""
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize EmailGenerator.
        
        Args:
            api_key: OpenAI API key (if None, reads from OPENAI_API_KEY env var)
        """
        # Priority: parameter > environment variable
        self.api_key = api_key or os.getenv('OPENAI_API_KEY')
        
        if not self.api_key:
            raise ValueError("OpenAI API key not provided. Please set OPENAI_API_KEY in .env file or pass it as a parameter.")
        
        self.client = OpenAI(api_key=self.api_key)
    
    def select_resume(self, job_data: Dict, backend_resume_path: str, fullstack_resume_path: str):
        """
        Select the most appropriate resume based on job requirements.
        
        Returns:
            Tuple of (selected_resume_path, resume_text)
        """
        job_content = (job_data.get('content', '') + ' ' + 
                      ' '.join(job_data.get('job_details', {}).get('technologies', []))).lower()
        
        # Check if job requires frontend/React
        frontend_keywords = ['react', 'frontend', 'front-end', 'ui', 'ux', 'angular', 'vue', 'javascript', 'typescript']
        has_frontend = any(keyword in job_content for keyword in frontend_keywords)
        
        # Check if job is primarily backend
        backend_keywords = ['.net', 'asp.net', 'c#', 'backend', 'api', 'sql server']
        has_backend = any(keyword in job_content for keyword in backend_keywords)
        
        # Decision logic
        if has_frontend and has_backend:
            # Full stack position
            print("✓ Job requires full-stack skills, using FullStack Resume")
            return (fullstack_resume_path, ResumeParser.parse_resume(fullstack_resume_path))
        elif has_backend:
            # Primarily backend
            print("✓ Job is primarily backend, using Backend Resume")
            return (backend_resume_path, ResumeParser.parse_resume(backend_resume_path))
        else:
            # Default to backend if unclear
            print("⚠ Job requirements unclear, defaulting to Backend Resume")
            return (backend_resume_path, ResumeParser.parse_resume(backend_resume_path))
    
    def _extract_key_experience(self, resume_text: str) -> str:
        """Extract key experience, technologies, and professional background from resume."""
        import re
        
        experience_points = []
        
        # Find years of experience (for context, not to use as metrics)
        years_pattern = r'(\d+)\s*(?:years?|yrs?)\s+of\s+experience'
        years = re.findall(years_pattern, resume_text, re.IGNORECASE)
        if years:
            max_years = max([int(y) for y in years if y.isdigit()])
            experience_points.append(f"Professional experience: {max_years} years in software development")
        
        # Extract key technologies mentioned
        tech_keywords = ['C#', 'ASP.NET', '.NET', 'SQL Server', 'MVC', 'Web API', 'React', 'JavaScript', 'Entity Framework', 'Azure', 'Docker']
        found_tech = []
        for tech in tech_keywords:
            if tech.lower() in resume_text.lower():
                found_tech.append(tech)
        if found_tech:
            experience_points.append(f"Key technologies: {', '.join(found_tech[:8])}")
        
        # Find professional roles and responsibilities
        role_keywords = ['developed', 'architected', 'designed', 'implemented', 'led', 'managed']
        professional_activities = []
        for keyword in role_keywords:
            pattern = rf'{keyword}[^.]*?\.'
            matches = re.findall(pattern, resume_text, re.IGNORECASE)
            if matches:
                professional_activities.extend([m.strip() for m in matches[:2] if len(m.strip()) > 20])
        
        if professional_activities:
            experience_points.append("Professional activities: " + " | ".join(professional_activities[:3]))
        
        return "\n".join(experience_points) if experience_points else "Strong technical background with comprehensive experience"
    
    def generate_email(self, job_data: Dict, resume_text: str, recipient_email: Optional[str] = None) -> Dict:
        """
        Generate a personalized job application email.
        
        Args:
            job_data: Scraped LinkedIn post data
            resume_text: Parsed resume text
            recipient_email: Email address to send to (from job_data if not provided)
            
        Returns:
            Dictionary with email subject and body
        """
        job_title = job_data.get('job_details', {}).get('job_title', 'Software Developer')
        company_info = job_data.get('author', {}).get('name', 'Hiring Manager')
        job_description = job_data.get('content', '')
        technologies = ', '.join(job_data.get('job_details', {}).get('technologies', []))
        experience_required = job_data.get('job_details', {}).get('experience_required', 'N/A')
        responsibilities = job_data.get('job_details', {}).get('responsibilities', [])
        required_skills = job_data.get('job_details', {}).get('required_skills', [])
        
        recipient = recipient_email or job_data.get('job_details', {}).get('contact_email', 'Hiring Manager')
        
        # Create prompt for OpenAI
        prompt = f"""You are an expert professional email writer specializing in creating FORMAL, STRONG, and COMPELLING job application emails. Write a professional email that demonstrates expertise, experience, and value in a formal business tone.

JOB POSTING DETAILS:
- Job Title: {job_title}
- Company/Recruiter: {company_info}
- Experience Required: {experience_required} years
- Technologies Mentioned: {technologies}
- Job Description: {job_description}

KEY RESPONSIBILITIES:
{chr(10).join('- ' + resp for resp in responsibilities[:5]) if responsibilities else 'Not specified'}

REQUIRED SKILLS:
{chr(10).join('- ' + skill for skill in required_skills[:10]) if required_skills else technologies}

CANDIDATE'S RESUME:
{resume_text[:3000]}

CRITICAL INSTRUCTIONS FOR A FORMAL, STRONG EMAIL:

1. FORMAL PROFESSIONAL TONE:
   - Use formal business language throughout
   - Address the recipient respectfully (Dear [Name/Title])
   - Maintain professional distance while showing interest
   - Avoid casual language, slang, or overly enthusiastic expressions
   - Use "I am" instead of "I'm", "I would" instead of "I'd"

2. OPEN WITH STRONG PROFESSIONAL STATEMENT:
   - Start with a formal introduction of your expertise and experience
   - Lead with your relevant experience and background
   - Example: "I am writing to express my interest in the [Position] role. With [X] years of experience in [technology/domain], I bring a strong foundation in..."
   - Establish credibility immediately

3. HIGHLIGHT EXPERIENCE & EXPERTISE (NO PERCENTAGES OR METRICS):
   - Focus on years of experience, technologies mastered, and professional achievements
   - Describe your expertise and skills qualitatively
   - Mention specific technologies, frameworks, and methodologies you've worked with
   - Highlight leadership experience, project complexity, and scope of work
   - Example: "My extensive experience in developing enterprise-level applications using C#, ASP.NET, and SQL Server..."
   - DO NOT use percentages, metrics, or numbers like "40%", "increased by X%", etc.

4. DEMONSTRATE PERFECT ALIGNMENT:
   - Explicitly connect your experience to the job requirements
   - Show how your skills match their needs
   - Example: "My proficiency in [specific technology] aligns directly with your requirement for..."
   - Reference specific responsibilities from the job posting

5. SHOW PROFESSIONAL VALUE:
   - Describe what you bring to the role professionally
   - Highlight your expertise, knowledge, and capabilities
   - Mention your approach to problem-solving and development
   - Focus on professional growth and contribution potential

6. USE FORMAL POWER WORDS:
   - "Extensive experience", "Proven expertise", "Strong foundation", "Comprehensive knowledge"
   - "Architected", "Developed", "Implemented", "Designed", "Led", "Managed"
   - "Dedicated", "Committed", "Experienced", "Skilled", "Proficient"
   - Avoid casual words or overly enthusiastic language

7. PROFESSIONAL ENTHUSIASM:
   - Express interest in a formal, professional manner
   - Example: "I am particularly interested in this opportunity because..."
   - "This role presents an excellent opportunity to..."
   - Maintain professional decorum

8. STRONG FORMAL CALL-TO-ACTION:
   - End with a professional, confident closing
   - Example: "I would welcome the opportunity to discuss how my experience and expertise can contribute to your team's success."
   - "I am available at your convenience to further discuss my qualifications and how I can add value to your organization."
   - "I look forward to the possibility of contributing to your team."

9. LENGTH & STRUCTURE:
   - 200-250 words (professional length)
   - 2-3 well-structured paragraphs
   - First paragraph: Professional introduction + experience summary
   - Second paragraph: Specific skills alignment + value proposition
   - Third paragraph: Professional interest + call-to-action

10. PERSONALIZATION:
    - Reference specific technologies and requirements from the job post
    - Show you understand the role and requirements
    - Avoid generic templates

11. SUBJECT LINE:
    - Professional and specific
    - Example: "Application for [Job Title] Position - [Years] Years of [Technology] Experience"
    - Or: "Experienced [Technology] Developer - Application for [Job Title]"
    - Max 60 characters, professional tone

IMPORTANT: 
- The "body" field should contain ONLY the main content paragraphs (2-3 paragraphs), NOT the greeting or closing
- Start directly with the first professional sentence
- NO percentages, metrics, or numbers - focus on experience, expertise, and professional achievements
- Maintain formal, professional business tone throughout

Format the response as JSON:
{{
    "subject": "Professional subject line (max 60 chars)",
    "body": "Main email content (2-3 formal paragraphs, start with professional introduction)",
    "greeting": "Dear [Name/Title]",
    "closing": "Best regards, [Your Name]"
}}

Remember: This must be a formal, professional email that demonstrates strong expertise and experience without using percentages or metrics. Focus on professional qualifications, experience, and value."""

        try:
            response = self.client.chat.completions.create(
                model="gpt-4o",  # Using GPT-4o for highest quality, professional emails
                messages=[
                    {"role": "system", "content": "You are an expert professional email writer with extensive experience in creating formal, strong, and compelling job application emails. You specialize in writing professional business emails that demonstrate expertise, experience, and value in a formal tone. Your emails are known for being professional, well-structured, and impactful without using percentages or metrics. You focus on experience, expertise, and professional qualifications."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,  # Balanced for professional tone
                max_tokens=1500  # Increased for detailed professional emails
            )
            
            email_content = response.choices[0].message.content.strip()
            
            # Try to parse JSON response
            try:
                # Remove markdown code blocks if present
                if email_content.startswith('```'):
                    email_content = email_content.split('```')[1]
                    if email_content.startswith('json'):
                        email_content = email_content[4:]
                email_dict = json.loads(email_content)
                
                # Replace placeholder with actual recipient
                if '[Name/Title]' in email_dict.get('greeting', ''):
                    email_dict['greeting'] = email_dict['greeting'].replace('[Name/Title]', company_info.split()[0] if company_info else 'Hiring Manager')
                
                if '[Your Name]' in email_dict.get('closing', ''):
                    email_dict['closing'] = email_dict['closing'].replace('[Your Name]', 'Gaurav')
                
                # Check if body already contains greeting to avoid duplication
                body_text = email_dict.get('body', '')
                greeting_text = email_dict.get('greeting', 'Dear Hiring Manager,')
                
                # If body already starts with a greeting, don't add another one
                if body_text.strip().startswith('Dear') or body_text.strip().startswith('Hello') or body_text.strip().startswith('Hi'):
                    full_body = f"{body_text}\n\n{email_dict.get('closing', 'Best regards,')}"
                else:
                    # Construct full email with greeting
                    full_body = f"{greeting_text}\n\n{body_text}\n\n{email_dict.get('closing', 'Best regards,')}"
                
                return {
                    "subject": email_dict.get('subject', f'Application for {job_title} Position'),
                    "body": full_body,
                    "recipient": recipient,
                    "raw_response": email_dict
                }
            except json.JSONDecodeError:
                # If JSON parsing fails, extract subject and body manually
                lines = email_content.split('\n')
                subject = lines[0].replace('Subject:', '').strip() if 'Subject:' in lines[0] else f'Application for {job_title} Position'
                body = '\n'.join(lines[1:]).strip()
                
                return {
                    "subject": subject,
                    "body": body,
                    "recipient": recipient
                }
                
        except Exception as e:
            print(f"Error generating email with OpenAI: {e}")
            # Fallback to a basic email template
            return self._generate_fallback_email(job_data, resume_text, recipient)
    
    def _generate_fallback_email(self, job_data: Dict, resume_text: str, recipient: str) -> Dict:
        """Generate a basic email template if OpenAI fails."""
        job_title = job_data.get('job_details', {}).get('job_title', 'Software Developer')
        company = job_data.get('author', {}).get('name', 'Hiring Manager').split()[0]
        
        # Extract key skills from resume (simple extraction)
        resume_lower = resume_text.lower()
        skills_mentioned = []
        tech_keywords = ['.net', 'c#', 'asp.net', 'mvc', 'sql server', 'react', 'javascript', 'web api']
        for keyword in tech_keywords:
            if keyword in resume_lower:
                skills_mentioned.append(keyword.title())
        
        subject = f"Application for {job_title} Position"
        body = f"""Dear {company},

I am writing to express my strong interest in the {job_title} position. With my experience in {', '.join(skills_mentioned[:3])} and passion for building scalable applications, I believe I would be a valuable addition to your team.

My background includes developing and maintaining .NET applications, working with SQL Server databases, and collaborating with cross-functional teams. I am particularly excited about this opportunity because it aligns perfectly with my expertise and career goals.

I would welcome the opportunity to discuss how my skills and experience can contribute to your team's success. Thank you for considering my application.

Best regards,
Gaurav"""
        
        return {
            "subject": subject,
            "body": body,
            "recipient": recipient
        }


class EmailSender:
    """Send emails via SMTP (Gmail, Outlook, etc.)."""
    
    def __init__(self, smtp_server: str = "smtp.gmail.com", smtp_port: int = 587):
        """
        Initialize email sender.
        
        Args:
            smtp_server: SMTP server address (default: Gmail)
            smtp_port: SMTP port (default: 587 for TLS)
        """
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
    
    def send_email(self, sender_email: str, sender_password: str, recipient_email: str, 
                   subject: str, body: str, sender_name: str = "Gaurav", 
                   attachments: Optional[List[str]] = None) -> bool:
        """
        Send an email via SMTP with optional attachments.
        
        Args:
            sender_email: Your email address
            sender_password: Your email password or app password
            recipient_email: Recipient email address
            subject: Email subject
            body: Email body
            sender_name: Your name to display
            attachments: List of file paths to attach (optional)
            
        Returns:
            True if email sent successfully, False otherwise
        """
        try:
            # Create message
            msg = MIMEMultipart()
            msg['From'] = f"{sender_name} <{sender_email}>"
            msg['To'] = recipient_email
            msg['Subject'] = subject
            
            # Add body to email
            msg.attach(MIMEText(body, 'plain'))
            
            # Add attachments if provided
            if attachments:
                for file_path in attachments:
                    if os.path.exists(file_path):
                        try:
                            with open(file_path, "rb") as attachment:
                                part = MIMEBase('application', 'octet-stream')
                                part.set_payload(attachment.read())
                            
                            encoders.encode_base64(part)
                            
                            # Get just the filename
                            filename = os.path.basename(file_path)
                            part.add_header(
                                'Content-Disposition',
                                f'attachment; filename= {filename}',
                            )
                            
                            msg.attach(part)
                            print(f"  ✓ Attached: {filename}")
                        except Exception as e:
                            print(f"  ⚠ Warning: Could not attach {file_path}: {e}")
                    else:
                        print(f"  ⚠ Warning: File not found: {file_path}")
            
            # Create SMTP session
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()  # Enable TLS encryption
            server.login(sender_email, sender_password)
            
            # Send email
            text = msg.as_string()
            server.sendmail(sender_email, recipient_email, text)
            server.quit()
            
            return True
            
        except smtplib.SMTPAuthenticationError:
            print("⚠ Authentication failed. Please check your email and password.")
            print("   For Gmail, make sure you're using an App Password, not your regular password.")
            return False
        except smtplib.SMTPException as e:
            print(f"⚠ SMTP error: {e}")
            return False
        except Exception as e:
            print(f"⚠ Error sending email: {e}")
            return False
    
    def send_gmail(self, sender_email: str, app_password: str, recipient_email: str,
                   subject: str, body: str, sender_name: str = "Gaurav",
                   attachments: Optional[List[str]] = None) -> bool:
        """
        Send email via Gmail with optional attachments (convenience method).
        
        Args:
            sender_email: Your Gmail address
            app_password: Gmail App Password (not regular password)
            recipient_email: Recipient email address
            subject: Email subject
            body: Email body
            sender_name: Your name to display
            attachments: List of file paths to attach (optional)
            
        Returns:
            True if email sent successfully, False otherwise
        """
        return self.send_email(sender_email, app_password, recipient_email, subject, body, sender_name, attachments)


def main():
    """Main function for testing."""
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python email_generator.py <linkedin_post_data.json> [OPENAI_API_KEY]")
        sys.exit(1)
    
    json_file = sys.argv[1]
    api_key = sys.argv[2] if len(sys.argv) > 2 else None
    
    # Load job data
    with open(json_file, 'r') as f:
        job_data = json.load(f)
    
    # Initialize email generator
    generator = EmailGenerator(api_key=api_key)
    
    # Find resume files
    script_dir = os.path.dirname(os.path.abspath(__file__))
    backend_resume = os.path.join(script_dir, 'Backend Resume.pdf')
    fullstack_resume = os.path.join(script_dir, 'FullStack Resume.pdf')
    
    # Select appropriate resume
    resume_path, resume_text = generator.select_resume(job_data, backend_resume, fullstack_resume)
    print(f"Using resume: {resume_path}\n")
    
    # Generate email
    print("Generating personalized email...")
    email = generator.generate_email(job_data, resume_text)
    
    # Print results
    print("\n" + "=" * 60)
    print("GENERATED EMAIL")
    print("=" * 60)
    print(f"\nTo: {email['recipient']}")
    print(f"Subject: {email['subject']}\n")
    print(email['body'])
    
    # Save to file
    output_file = "generated_email.txt"
    with open(output_file, 'w') as f:
        f.write(f"To: {email['recipient']}\n")
        f.write(f"Subject: {email['subject']}\n\n")
        f.write(email['body'])
    
    print(f"\n✓ Email saved to: {output_file}")


if __name__ == "__main__":
    main()

