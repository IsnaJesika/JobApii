import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import json
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException
from collections import Counter # Digunakan untuk analisis statistik data

class LokerScraperAdvanced:
    def __init__(self, use_selenium=True):
        self.base_url = "https://www.loker.id"
        self.use_selenium = use_selenium
        
        if use_selenium:
            self.setup_selenium()
        else:
            self.session = requests.Session()
            self.session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            })
    
    def setup_selenium(self):
        """Setup Selenium WebDriver"""
        chrome_options = Options()
        chrome_options.add_argument('--headless')  # Jalankan di latar belakang tanpa membuka jendela browser
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--window-size=1920,1080') # Ukuran jendela virtual
        chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit=537.36')
        
        try:
            self.driver = webdriver.Chrome(options=chrome_options)
            self.wait = WebDriverWait(self.driver, 10) # Tunggu hingga 10 detik
        except WebDriverException as e: 
            print(f"Error saat menyiapkan Selenium WebDriver: {e}")
            print("Pastikan Chromedriver terinstall dan kompatibel dengan versi Google Chrome Anda.")
            print("Fallback ke mode requests...")
            self.use_selenium = False
            self.session = requests.Session() 
            self.session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            })
    
    def get_page_content_selenium(self, url):
        """Mengambil konten halaman web menggunakan Selenium WebDriver."""
        if not self.use_selenium or not hasattr(self, 'driver') or self.driver is None:
            # Jika Selenium tidak berhasil disiapkan, gunakan requests sebagai fallback
            print(f"Selenium tidak tersedia atau driver tidak siap. Menggunakan requests untuk {url}")
            return self.get_page_content_requests(url)

        try:
            self.driver.get(url)
            # Tunggu elemen <body> halaman muncul sebagai indikasi halaman sudah mulai dimuat
            self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "body"))) 
            time.sleep(3)  # Beri waktu ekstra untuk JavaScript dan CSS dimuat sepenuhnya
            
            # Scroll ke bawah untuk memastikan konten yang dimuat secara 'lazy-loaded' muncul
            last_height = self.driver.execute_script("return document.body.scrollHeight")
            for _ in range(2): # Coba scroll 2 kali untuk memastikan
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2) # Tunggu setelah scroll
                new_height = self.driver.execute_script("return document.body.scrollHeight")
                if new_height == last_height: # Jika tinggi halaman tidak bertambah, berhenti scroll
                    break
                last_height = new_height
            
            return BeautifulSoup(self.driver.page_source, 'html.parser')
        except TimeoutException:
            print(f"Timeout (lebih dari 10 detik) saat memuat halaman dengan Selenium: {url}")
        except Exception as e:
            print(f"Error tak terduga dengan Selenium untuk {url}: {e}")
        return None
    
    def get_page_content_requests(self, url):
        """Mengambil konten halaman web menggunakan library requests."""
        try:
            response = self.session.get(url, timeout=10) # Set timeout 10 detik
            response.raise_for_status() # Akan memicu HTTPError untuk status kode 4xx/5xx
            return BeautifulSoup(response.content, 'html.parser')
        except requests.exceptions.RequestException as e:
            print(f"Error dengan requests untuk {url}: {e}")
            return None
            
    def get_job_details(self, job_link):
        """Mengambil detail lengkap dari halaman pekerjaan individual."""
        job_details = {
            'full_description': 'N/A',
            'company_description': 'N/A',
            'company_name_detailed': 'N/A',
            'company_industry': 'N/A',
            'company_size': 'N/A',
            'company_logo_url_detail': 'N/A', # URL logo yang ditemukan di halaman detail
            'company_profile_link': 'N/A' # Link ke halaman profil perusahaan jika ada
        }
        
        full_url = job_link if job_link.startswith('http') else f"{self.base_url}{job_link}"
        
        soup = None 
        # Coba ambil konten menggunakan Selenium (jika diaktifkan) atau requests
        if self.use_selenium:
            soup = self.get_page_content_selenium(full_url)
        else:
            soup = self.get_page_content_requests(full_url)
            
        if not soup:
            print(f"Tidak berhasil mendapatkan konten halaman detail untuk: {full_url}")
            return job_details
            
        try:
            # --- Ekstraksi Deskripsi Pekerjaan Lengkap ---
            # Menggunakan berbagai selector umum yang mungkin berisi deskripsi pekerjaan
            description_elements = soup.find_all('div', {'class': lambda x: x and ('description-body' in x or 'job-description' in x or 'job-detail-content' in x or 'content-section' in x or 'main-description' in x)}) + \
                                   soup.find_all('div', id='job-description') + \
                                   soup.find_all('section', class_='job-description-section') + \
                                   soup.find_all('div', class_='text-gray-700') + \
                                   soup.find_all('div', class_='job-detail-box__body')

            full_description_parts = []
            for elem in description_elements:
                text_content = elem.get_text(' ', strip=True)
                if text_content and len(text_content) > 50: # Filter teks yang terlalu pendek (mungkin bukan deskripsi)
                    full_description_parts.append(text_content)
            
            if full_description_parts:
                job_details['full_description'] = "\n\n".join(full_description_parts) # Gabungkan bagian-bagian deskripsi

            # --- Ekstraksi Detail Perusahaan ---
            # Cari link ke halaman profil perusahaan (seringkali terpisah)
            company_profile_link_elem = soup.find('a', href=re.compile(r'/perusahaan/|/company/'))
            if company_profile_link_elem and company_profile_link_elem.get('href'):
                company_profile_url = company_profile_link_elem['href']
                if not company_profile_url.startswith('http'):
                    company_profile_url = f"{self.base_url}{company_profile_url}"
                job_details['company_profile_link'] = company_profile_url
                
            # Ekstraksi detail perusahaan dari halaman lowongan itu sendiri (jika ada)
            company_info_section = soup.find('div', class_='company-profile') or \
                                   soup.find('section', class_='company-info') or \
                                   soup.find('div', {'class': lambda x: x and ('company-detail' in x or 'job-company-info' in x or 'company-overview' in x)}) or \
                                   soup.find('section', {'class': lambda x: x and 'about-company' in x})
            
            if company_info_section:
                company_name_elem = company_info_section.find('h2', class_='company-name') or \
                                    company_info_section.find('a', class_='company-link') or \
                                    company_info_section.find('span', class_='company-name') or \
                                    company_info_section.find('h1', class_='text-3xl') 

                if company_name_elem:
                    job_details['company_name_detailed'] = company_name_elem.get_text(strip=True)

                company_desc_elem = company_info_section.find('div', class_='company-description') or \
                                    company_info_section.find('p', class_='about-company') or \
                                    company_info_section.find('div', {'class': lambda x: x and ('company-about' in x or 'profile-about' in x or 'about-us' in x)}) or \
                                    company_info_section.find('div', class_='mt-4 text-gray-700') 

                if company_desc_elem:
                    job_details['company_description'] = company_desc_elem.get_text(' ', strip=True)

                # Loop untuk industri dan ukuran perusahaan
                for item in company_info_section.find_all(['dt', 'dd', 'div', 'li', 'span', 'p']): 
                    text = item.get_text(strip=True)
                    
                    if job_details['company_industry'] == 'N/A': 
                        match_industry = re.search(r'(?:Industri|Industry)[:\s]*([a-zA-Z0-9\s,&-]+)', text, re.IGNORECASE)
                        if match_industry:
                            job_details['company_industry'] = match_industry.group(1).strip()

                    if job_details['company_size'] == 'N/A': 
                        match_size = re.search(r'(?:Ukuran Perusahaan|Company Size)[:\s]*([\d\s+-]+(?:Karyawan|orang|employees)?)', text, re.IGNORECASE)
                        if match_size:
                            job_details['company_size'] = match_size.group(1).strip()
            
            # --- Ekstraksi Logo dari Halaman Detail (menggunakan Selenium jika aktif) ---
            logo_element_selenium = None
            if self.use_selenium and hasattr(self, 'driver'): # Pastikan driver ada dan aktif
                try:
                    # Prioritaskan <img> tag dengan src/data-src
                    logo_element_selenium = self.driver.find_element(By.CSS_SELECTOR, 'div.company-header img.logo') or \
                                            self.driver.find_element(By.CSS_SELECTOR, 'img.company-logo') or \
                                            self.driver.find_element(By.CSS_SELECTOR, 'div.profile-image img') or \
                                            self.driver.find_element(By.CSS_SELECTOR, 'a[href*="company"] img') or \
                                            self.driver.find_element(By.CSS_SELECTOR, 'div[class*="company-logo"] img') or \
                                            self.driver.find_element(By.CSS_SELECTOR, 'img[alt*="logo"]')
                except NoSuchElementException:
                    pass 

                if not logo_element_selenium: # Jika img tidak ditemukan, coba cari elemen div/span dengan background-image
                    try:
                        logo_element_selenium = self.driver.find_element(By.CSS_SELECTOR, 'div.company-logo-wrapper') or \
                                                self.driver.find_element(By.CSS_SELECTOR, 'span.logo-placeholder') or \
                                                self.driver.find_element(By.CSS_SELECTOR, 'div.company-logo') or \
                                                self.driver.find_element(By.CSS_SELECTOR, 'div[style*="background-image"]') 
                    except NoSuchElementException:
                        pass 

                if logo_element_selenium:
                    logo_src = logo_element_selenium.get_attribute('src')
                    if not logo_src: 
                        logo_src = logo_element_selenium.get_attribute('data-src')

                    if not logo_src: # Jika src/data-src tidak ada, coba ambil background-image dari CSS
                        style_attribute = logo_element_selenium.get_attribute('style')
                        if style_attribute and 'background-image' in style_attribute:
                            match = re.search(r'url\("?\'?([^"\')]+)"?\'?\)', style_attribute)
                            if match:
                                logo_src = match.group(1)
                        else: # Jika tidak ada style attribute, coba computed style
                            try:
                                computed_style = logo_element_selenium.value_of_css_property('background-image')
                                if computed_style and 'url(' in computed_style:
                                    match = re.search(r'url\("?\'?([^"\')]+)"?\'?\)', computed_style)
                                    if match:
                                        logo_src = match.group(1)
                            except Exception as e_css:
                                print(f"  [DEBUG] Error getting computed style for logo: {e_css}")

                    if logo_src:
                        logo_src = logo_src.strip('"\'') 
                        if not logo_src.startswith('http'):
                            logo_src = self.base_url + logo_src
                        job_details['company_logo_url_detail'] = logo_src

        except Exception as e:
            print(f"Error saat mengekstrak detail lowongan dari {full_url}: {e}")
            
        return job_details

    def extract_job_from_loker_card(self, job_card):
        """Ekstrak data dasar dari kartu pekerjaan yang terlihat di halaman daftar."""
        job_data = {
            'title': 'N/A',
            'company': 'N/A', 
            'location': 'N/A',
            'salary': 'N/A',
            'employment_type': 'N/A',
            'education': 'N/A',
            'experience': 'N/A',
            'level': 'N/A',
            'category': 'N/A',
            'specialty': 'N/A',
            'posted_date': 'N/A',
            'link': 'N/A',
            'logo_url': 'N/A' # URL logo dari kartu lowongan
        }
        
        try:
            # Ekstraksi Title dan Link
            title_selectors = [
                'h3 a', 'h4 a', 'h5 a', # Prioritas: judul yang sekaligus link
                '.job-title a', '.title a', '.position a',
                'h3', 'h4', 'h5',
                '.job-title', '.title', '.position',
                'a[href*="lowongan"]', 'a[href*="job"]'
            ]
            
            for selector in title_selectors:
                title_elem = job_card.select_one(selector)
                if title_elem and title_elem.get_text(strip=True):
                    job_data['title'] = title_elem.get_text(strip=True)
                    if title_elem.name == 'a' and title_elem.get('href'):
                        job_data['link'] = title_elem['href']
                    break
            
            # Fallback jika link tidak ditemukan dari judul
            if job_data['link'] == 'N/A':
                link_elem = job_card.find('a', href=True)
                if link_elem:
                    job_data['link'] = link_elem['href']
            
            # --- EKSTRAKSI LOGO DARI KARTU LOWONGAN ---
            # Menggunakan selector yang ditemukan: img.w-11.h-11... atau img dengan src berisi loker.id/img
            logo_elem = job_card.select_one('img.w-11.h-11.object-cover.aspect-square.bg-lace.rounded-full') or \
                        job_card.select_one('img[src*="loker.id/img/"]') or \
                        job_card.select_one('img[alt*="logo"]') or \
                        job_card.select_one('div[class*="logo"] img')
            
            if logo_elem:
                logo_src = logo_elem.get('src')
                if not logo_src: 
                    logo_src = logo_elem.get('data-src') # Coba data-src untuk lazy loading

                if logo_src:
                    if not logo_src.startswith('http'): # Pastikan URL logo absolut
                        logo_src = self.base_url + logo_src
                    job_data['logo_url'] = logo_src
            # --- AKHIR EKSTRAKSI LOGO ---

            # Ekstrak info lain dari teks kartu
            card_text = job_card.get_text(' ', strip=True)
            
            # Ekstraksi Company Name
            company_elem = job_card.select_one('.company-name') or \
                           job_card.select_one('.company-info strong') or \
                           job_card.select_one('.company-info a') or \
                           job_card.select_one('p.company')
            if company_elem:
                job_data['company'] = company_elem.get_text(strip=True)
            else: # Fallback ke regex jika elemen spesifik tidak ditemukan
                company_patterns = [
                    r'PT\s+[A-Z][a-zA-Z\s&.,-]+',
                    r'CV\s+[A-Z][a-zA-Z\s&.,-]+',
                    r'[A-Z][a-zA-Z\s&.,-]+(?:\s+Ltd\.?|\s+Inc\.?|\s+Corp\.?|\s+Tbk\.?)',
                ]
                for pattern in company_patterns:
                    match = re.search(pattern, card_text)
                    if match:
                        job_data['company'] = match.group().strip()
                        break
            
            # Ekstraksi Lokasi
            location_elem = job_card.select_one('.location') or \
                            job_card.select_one('.job-location') or \
                            job_card.select_one('.fa-map-marker-alt + span') 
            if location_elem:
                job_data['location'] = location_elem.get_text(strip=True)
            else: # Fallback ke keywords
                location_keywords = [
                    'Jakarta', 'Surabaya', 'Bandung', 'Medan', 'Semarang', 'Makassar',
                    'Palembang', 'Tangerang', 'Depok', 'Bogor', 'Bekasi', 'Yogyakarta',
                    'Solo', 'Malang', 'Bali', 'Batam', 'Balikpapan', 'Pontianak',
                    'Aceh', 'Ambon', 'Banda Aceh', 'Bandar Lampung', 'Banjarmasin', 'Bengkulu',
                    'Cilegon', 'Cimahi', 'Denpasar', 'Gorontalo', 'Jambi', 'Jayapura',
                    'Kendari', 'Kupang', 'Mataram', 'Manado', 'Palu', 'Pangkal Pinang',
                    'Pekanbaru', 'Pontianak', 'Samarinda', 'Serang', 'Sorong', 'Tasikmalaya',
                    'Ternate', 'Tidore Kepulauan','Papua', 'Maluku'
                ] 
                for location in location_keywords:
                    if location in card_text:
                        job_data['location'] = location
                        break
            
            # Ekstraksi Salary
            salary_elem = job_card.select_one('.salary') or \
                          job_card.select_one('.job-salary') or \
                          job_card.select_one('.fa-money-bill-wave + span')
            if salary_elem:
                job_data['salary'] = salary_elem.get_text(strip=True)
            else:
                salary_pattern = r'(Rp\s*[\d.,]+(?:\s*(?:juta|ribu|miliar))?)(?:\s*-\s*(Rp\s*[\d.,]+(?:\s*(?:juta|ribu|miliar))?))?' 
                salary_match = re.search(salary_pattern, card_text, re.IGNORECASE)
                if salary_match:
                    job_data['salary'] = salary_match.group().strip()
            
            # Ekstraksi Employment Type
            employment_type_elem = job_card.select_one('.employment-type') or \
                                   job_card.select_one('.job-type') or \
                                   job_card.select_one('.fa-clock + span')
            if employment_type_elem:
                job_data['employment_type'] = employment_type_elem.get_text(strip=True)
            else:
                if 'Full Time' in card_text:
                    job_data['employment_type'] = 'Full Time'
                elif 'Part Time' in card_text:
                    job_data['employment_type'] = 'Part Time'
                elif 'Contract' in card_text:
                    job_data['employment_type'] = 'Contract'
                elif 'Freelance' in card_text:
                    job_data['employment_type'] = 'Freelance'
                elif 'Internship' in card_text:
                    job_data['employment_type'] = 'Internship'
                elif 'Tetap' in card_text: 
                    job_data['employment_type'] = 'Full Time (Tetap)'
                elif 'Kontrak' in card_text: 
                    job_data['employment_type'] = 'Contract'
            
            # Ekstraksi Education Level
            education_elem = job_card.select_one('.education-level') or \
                             job_card.select_one('.job-education') or \
                             job_card.select_one('.fa-graduation-cap + span')
            if education_elem:
                job_data['education'] = education_elem.get_text(strip=True)
            else:
                education_levels = ['SMA', 'SMK', 'STM', 'D1', 'D2', 'D3', 'S1', 'S2', 'S3', 'Diploma', 'Sarjana']
                for edu in education_levels:
                    if edu in card_text:
                        job_data['education'] = edu
                        break
            
            # Ekstraksi Experience
            experience_elem = job_card.select_one('.experience') or \
                              job_card.select_one('.job-experience') or \
                              job_card.select_one('.fa-briefcase + span')
            if experience_elem:
                job_data['experience'] = experience_elem.get_text(strip=True)
            else:
                exp_patterns = [
                    r'(\d+)\s*-\s*(\d+)\s+Tahun\s+Pengalaman',
                    r'Lebih dari\s+(\d+)\s+Tahun',
                    r'Fresh Graduate',
                    r'Entry Level',
                    r'Junior',
                    r'Senior',
                    r'Min\.\s+(\d+)\s+Tahun'
                ]
                for pattern in exp_patterns:
                    match = re.search(pattern, card_text, re.IGNORECASE)
                    if match:
                        job_data['experience'] = match.group().strip()
                        break
            
            # Ekstraksi Level
            level_elem = job_card.select_one('.job-level') or \
                         job_card.select_one('.fa-user-tie + span')
            if level_elem:
                job_data['level'] = level_elem.get_text(strip=True)
            else:
                levels = ['Staff', 'Officer', 'Supervisor', 'Manager', 'Director', 'Entry Level', 'Junior', 'Senior', 'Executive']
                for level in levels:
                    if level in card_text:
                        job_data['level'] = level
                        break

            # Ekstraksi Posted Date
            posted_date_elem = job_card.select_one('.posted-date') or \
                               job_card.select_one('.job-posted-date') or \
                               job_card.select_one('time') or \
                               job_card.select_one('span.text-muted')
            if posted_date_elem:
                job_data['posted_date'] = posted_date_elem.get_text(strip=True)
            
        except Exception as e:
            print(f"Error ekstrak job card: {e}")
            
        return job_data

    def scrape_jobs_from_page(self, page_url, get_details=False):
        """Scrape pekerjaan dari satu halaman."""
        print(f"Scraping: {page_url}")
        
        if self.use_selenium:
            soup = self.get_page_content_selenium(page_url)
        else:
            soup = self.get_page_content_requests(page_url)
        
        if not soup:
            return []
        
        jobs = []
        
        # Selector untuk job cards
        job_selectors = [
            'div.job-listing-item', 
            'div.job-item',
            'div.job-card',  
            'div.vacancy-item',
            'div.listing-item',
            'article.job',
            'li.job-listing',
            'div[class*="job-"]', # Fleksibel untuk kelas yang mengandung "job-"
            'div[class*="vacancy-"]',
            'div[class*="listing-"]',
            'div[class*="card"]',
            'div.relative.group.hover:shadow-md.transition-all.duration-300.rounded-lg.bg-white.p-5.mb-3' # Selector Loker.id yang lebih spesifik
        ]
        
        job_cards = []
        for selector in job_selectors:
            cards = soup.select(selector)
            if cards:
                job_cards = cards
                print(f"Ditemukan {len(cards)} kartu lowongan dengan selector: {selector}")
                break
        
        # Fallback jika selector spesifik tidak menemukan apa-apa
        if not job_cards:
            all_divs = soup.find_all('div')
            job_cards = []
            for div in all_divs:
                text = div.get_text(' ', strip=True)
                # Heuristik: div yang memiliki teks cukup panjang dan mengandung keyword lowongan umum
                if len(text) > 50 and any(keyword in text for keyword in ['Full Time', 'Part Time', 'Sarjana', 'SMA', 'D3', 'S1', 'Manager', 'Staff', 'Tahun Pengalaman']):
                    # Pastikan div juga mengandung link atau elemen judul yang umum
                    if div.find('a', href=True) and (div.find('h3') or div.find('h4') or div.find('h5') or div.find('div', class_='job-title')):
                        job_cards.append(div)
            
            print(f"Ditemukan {len(job_cards)} potensi kartu lowongan dari filter umum.")
        
        # Ekstrak data dari setiap kartu lowongan yang ditemukan
        for i, card in enumerate(job_cards):
            job_data = self.extract_job_from_loker_card(card)
            
            # Hanya tambahkan jika judul dan link lowongan valid
            if job_data['title'] != 'N/A' and len(job_data['title']) > 3 and job_data['link'] != 'N/A':
                
                # Jika diminta detail lebih lanjut (untuk Complete/Hybrid Mode)
                if get_details:
                    print(f"  📄 Mengambil detail job {i+1} dari {len(job_cards)}: {job_data['title'][:50]}...")
                    job_details = self.get_job_details(job_data['link'])
                    # Prioritaskan URL logo dari halaman detail jika ditemukan
                    if job_details['company_logo_url_detail'] != 'N/A':
                        job_data['logo_url'] = job_details['company_logo_url_detail']
                    # Gabungkan data dasar dengan detail yang ditemukan
                    job_data.update(job_details) 
                    
                    time.sleep(1) # Jeda antar permintaan detail untuk menghindari pemblokiran
                    
                jobs.append(job_data)
        
        print(f"Berhasil mengekstrak {len(jobs)} pekerjaan dari halaman ini.")
        return jobs
    
    def scrape_multiple_pages(self, base_url, start_page=1, max_pages=239, target_jobs=300, get_details=False):
        """Scrape pekerjaan dari beberapa halaman hingga target terpenuhi atau max_pages tercapai."""
        all_jobs = []
        consecutive_empty_pages = 0 # Menghitung halaman kosong berturut-turut
        
        for page in range(start_page, start_page + max_pages):
            # Konstruksi URL halaman
            if 'page/' in base_url: # Jika base_url sudah mengandung '/page/', ganti nomor halamannya
                page_url = re.sub(r'page/\d+', f'page/{page}', base_url)
            else: # Jika tidak, tambahkan '/page/X' di akhir
                page_url = f"{base_url}/page/{page}"
            
            jobs = self.scrape_jobs_from_page(page_url, get_details=get_details)
            all_jobs.extend(jobs)
            
            print(f"Halaman {page}: {len(jobs)} pekerjaan | Total terkumpul: {len(all_jobs)}")
            
            if not jobs: # Jika tidak ada pekerjaan ditemukan di halaman ini
                consecutive_empty_pages += 1
                print(f"Halaman kosong berturut-turut: {consecutive_empty_pages}")
                
                if consecutive_empty_pages >= 3: # Berhenti jika 3 halaman berturut-turut kosong
                    print("Menghentikan scraping karena terlalu banyak halaman kosong berturut-turut.")
                    break
            else:
                consecutive_empty_pages = 0 # Reset hitungan jika ada pekerjaan ditemukan
            
            if len(all_jobs) >= target_jobs: # Berhenti jika target pekerjaan sudah tercapai
                print(f"✅ Target {target_jobs} pekerjaan tercapai! Total: {len(all_jobs)}")
                break
            
            if page % 5 == 0: # Cetak progress setiap 5 halaman
                progress = (len(all_jobs) / target_jobs) * 100
                print(f"Progress: {progress:.1f}% ({len(all_jobs)}/{target_jobs})")
            
            time.sleep(2) # Jeda antar halaman untuk menghindari pemblokiran
        
        return all_jobs
    
    def scrape_with_search_terms(self, search_terms=None, target_jobs=300, get_details=False):
        """Scrape lowongan berdasarkan kata kunci pencarian."""
        if search_terms is None:
            search_terms = [
                'teknik sipil', 'konstruksi', 'drafter', 'surveyor', 'site engineer', 'civil engineer',
                'struktur bangunan', 'jalan dan jembatan', 'quantity surveyor', 'estimator', 'project engineer',
                'bim engineer', 'perencanaan konstruksi', 'pengawas lapangan',

                # Teknik Mesin & Energi
                'teknik mesin', 'konversi energi', 'maintenance', 'mechanical engineer', 'manufaktur',
                'operator cnc', 'production engineer', 'hvac', 'pembangkit listrik', 'power plant',
                'teknik produksi', 'teknisi mesin', 'quality control mesin', 'energi terbarukan',

                # Teknik Elektro & Elektronika
                'teknik elektro', 'elektronika', 'plc', 'teknisi listrik', 'electrical engineer',
                'automation', 'control system', 'scada', 'instrumentasi', 'panel listrik',

                # Telekomunikasi
                'teknik telekomunikasi', 'network engineer', 'noc engineer', 'bts engineer', 'fiber optic',
                'wireless', 'rf engineer', 'voip', 'iot', 'telekomunikasi',

                # Informatika & Komputer
                'programmer', 'software developer', 'web developer', 'frontend developer', 'backend developer',
                'it support', 'network administrator', 'cybersecurity', 'data analyst', 'data scientist',
                'ui/ux designer', 'mobile developer', 'flutter', 'devops', 'database administrator',
                'game developer', 'cloud engineer', 'fullstack developer', 'machine learning',

                # Akuntansi & Keuangan
                'akuntansi', 'akuntan', 'accounting', 'tax', 'pajak', 'auditor', 'finance',
                'financial analyst', 'payroll', 'anggaran', 'akuntansi manajerial', 'compliance',

                # Perbankan
                'perbankan', 'bank', 'teller', 'customer service', 'account officer',
                'kredit analis', 'wealth management', 'funding officer', 'bank syariah',

                # Administrasi Bisnis & Manajemen
                'administrasi', 'admin kantor', 'sekretaris', 'marketing', 'pemasaran', 'sales',
                'bisnis', 'digital marketing', 'public relations', 'business development', 'hrd',
                'logistik', 'purchasing', 'manajemen bisnis', 'e-commerce', 'event organizer',
                'ekspor impor', 'supply chain'
            ]
        
        all_jobs = []
        
        for term in search_terms:
            print(f"\n=== MENCARI LOWONGAN UNTUK KATA KUNCI: '{term}' ===")
            
            search_url = f"{self.base_url}/search?q={term}"
            
            jobs = self.scrape_multiple_pages(search_url, start_page=1, max_pages=10, target_jobs=target_jobs, get_details=get_details)
            all_jobs.extend(jobs)
            
            print(f"Dari pencarian '{term}': {len(jobs)} pekerjaan ditemukan.")
            print(f"Total keseluruhan pekerjaan terkumpul: {len(all_jobs)}")
            
            if len(all_jobs) >= target_jobs:
                print(f"✅ Target {target_jobs} pekerjaan tercapai!")
                break
            
            time.sleep(3) # Jeda antar pencarian kata kunci
        
        return all_jobs
    
    def close(self):
        """Menutup Selenium WebDriver dengan aman."""
        if self.use_selenium and hasattr(self, 'driver') and self.driver:
            print("Menutup Selenium WebDriver...")
            self.driver.quit() # Tutup driver Chrome
    
    def save_to_file(self, jobs, filename='loker_jobs'):
        """Menyimpan data pekerjaan ke file CSV dan JSON."""
        if not jobs:
            print("Tidak ada data untuk disimpan.")
            return
        
        # Hapus duplikat berdasarkan kombinasi judul, perusahaan, dan lokasi (lebih robust)
        seen = set()
        unique_jobs = []
        for job in jobs:
            # Menggunakan tuple dari string lowercase sebagai kunci duplikasi
            key = (job['title'].lower(), job['company'].lower(), job['location'].lower())
            if key not in seen:
                seen.add(key)
                unique_jobs.append(job)
        
        jobs = unique_jobs # Update daftar pekerjaan menjadi yang unik
        
        print(f"Sebelum penghapusan duplikat: {len(jobs)} pekerjaan.")
        print(f"Setelah penghapusan duplikat: {len(unique_jobs)} pekerjaan unik.")

        # Simpan ke CSV
        df = pd.DataFrame(jobs)
        df.to_csv(f'{filename}.csv', index=False, encoding='utf-8')
        print(f"Data disimpan ke {filename}.csv")
        
        # Simpan ke JSON
        with open(f'{filename}.json', 'w', encoding='utf-8') as f:
            json.dump(jobs, f, ensure_ascii=False, indent=2) # indent=2 untuk format JSON yang mudah dibaca
        print(f"Data disimpan ke {filename}.json")
        
        # --- Statistik Hasil Scraping ---
        print(f"\n=== STATISTIK HASIL SCRAPING ===")
        print(f"Total pekerjaan unik yang terkumpul: {len(jobs)}")
        print(f"Jumlah perusahaan unik: {len(set(job['company'] for job in jobs if job['company'] != 'N/A'))}")
        print(f"Jumlah lokasi unik: {len(set(job['location'] for job in jobs if job['location'] != 'N/A'))}")
        print(f"Jumlah kategori tipe pekerjaan unik: {len(set(job['employment_type'] for job in jobs if job['employment_type'] != 'N/A'))}")
        
        # Tampilkan beberapa contoh data untuk verifikasi cepat
        print(f"\n=== CONTOH DATA HASIL SCRAPING (5 Teratas) ===")
        for i, job in enumerate(jobs[:5]):
            print(f"{i+1}. Judul: {job['title']}")
            print(f"    Perusahaan: {job['company']}")
            print(f"    Lokasi: {job['location']}")
            print(f"    Tipe Pekerjaan: {job['employment_type']}")
            print(f"    Pendidikan: {job['education']}")
            print(f"    URL Logo (dari kartu): {job['logo_url'][:70]}..." if job['logo_url'] != 'N/A' else "    URL Logo (dari kartu): N/A")
            print(f"    Deskripsi Lengkap: {job['full_description'][:100]}..." if job['full_description'] != 'N/A' else "    Deskripsi Lengkap: N/A")
            print(f"    Deskripsi Perusahaan: {job['company_description'][:100]}..." if job['company_description'] != 'N/A' else "    Deskripsi Perusahaan: N/A")
            print("-" * 30)
            
    def scrape_multiple_categories(self, categories=None, pages_per_category=10, target_jobs=300, get_details=False):
        """Scrape lowongan dari berbagai kategori untuk mendapatkan lebih banyak data."""
        if categories is None:
            categories = [
                'cari-lowongan-kerja', 'lowongan-kerja-jakarta', 'lowongan-kerja-surabaya',  
                'lowongan-kerja-bandung', 'lowongan-kerja-medan', 'lowongan-kerja-semarang',
                'lowongan-kerja-fresh-graduate', 'lowongan-kerja-staff', 'lowongan-kerja-full-time',
                'lowongan-kerja-part-time', 'lowongan-kerja-management', 'lowongan-kerja-teknik',
                'lowongan-kerja-marketing', 'lowongan-kerja-sales'
            ]
        
        all_jobs = []
        
        for category in categories:
            print(f"\n=== SCRAPING KATEGORI: '{category}' ===") 
            
            if category.startswith('http'): # Jika kategori adalah URL penuh
                base_url = category
            else: # Jika hanya slug kategori
                base_url = f"{self.base_url}/{category}"
            
            jobs = self.scrape_multiple_pages(base_url, start_page=1, max_pages=pages_per_category, target_jobs=target_jobs, get_details=get_details)
            all_jobs.extend(jobs)
            
            print(f"Dari kategori '{category}': {len(jobs)} pekerjaan ditemukan.")
            print(f"Total keseluruhan pekerjaan terkumpul: {len(all_jobs)}")
            
            if len(all_jobs) >= target_jobs:
                print(f"✅ Target {target_jobs} pekerjaan tercapai dari {len(categories)} kategori!")
                break
            
            time.sleep(5) # Jeda antar kategori

        return all_jobs

def main():
    """Fungsi utama untuk menjalankan proses scraping."""
    print("=== LOKER.ID SMART JOB SCRAPER ===")
    print("Selamat datang! Scraper ini akan mengumpulkan data lowongan kerja dari Loker.id.")
    print("Pilih mode scraping yang Anda inginkan:")
    print("1. 🚀 **Fast Mode**: Mengambil data dasar lowongan + URL logo dari halaman daftar.")
    print("    *(Cepat, sekitar 300+ lowongan dalam 15 menit)*")
    print("2. 📊 **Complete Mode**: Mengambil detail lengkap (deskripsi, profil perusahaan) + URL logo dari halaman detail.")
    print("    *(Lebih lambat, cocok untuk data pelatihan model, target sekitar 100-200 lowongan)*")
    print("3. 🎯 **Hybrid Mode**: Menggabungkan Fast Mode dengan detail lengkap untuk 50 lowongan teratas.")
    print("    *(Keseimbangan antara kecepatan dan detail untuk sampel data)*")
    print("4. 📈 **Extensive Mode**: Mengumpulkan data dasar + logo dari berbagai sumber (halaman utama, kategori, pencarian).")
    print("    *(Agresif untuk mencapai target 300+ lowongan dasar, tanpa detail lengkap per job)*")
    
    mode = input("\nMasukkan pilihan mode (1/2/3/4): ").strip()
    
    TARGET_JOBS = 300 # Target default jumlah pekerjaan yang ingin dikumpulkan
    all_jobs = [] # List untuk menyimpan semua data pekerjaan yang terkumpul
    filename = 'loker_jobs_output' # Nama file default untuk menyimpan hasil

    # Inisialisasi scraper
    scraper = LokerScraperAdvanced(use_selenium=True)
    
    try:
        # Logika berdasarkan mode yang dipilih pengguna
        if mode == "1":
            print("\n🚀 Memulai Fast Mode...")
            all_jobs = scraper.scrape_multiple_pages(
                "https://www.loker.id/cari-lowongan-kerja/page/1", 
                start_page=1, max_pages=50, target_jobs=TARGET_JOBS, get_details=False # get_details=False karena hanya data dasar
            )
            filename = 'loker_jobs_fast_with_logos'
            
        elif mode == "2":
            print("\n📊 Memulai Complete Mode...")
            print("⚠️ Perhatian: Proses ini akan memakan waktu lebih lama karena setiap lowongan akan dikunjungi halaman detailnya.")
            all_jobs = scraper.scrape_multiple_pages(
                "https://www.loker.id/cari-lowongan-kerja/page/1", 
                start_page=1, max_pages=239, target_jobs=239, get_details=True # Target jobs di Complete Mode bisa disesuaikan, misal 150
            )
            filename = 'loker_jobs_complete_with_details_and_logos'
            
        elif mode == "3":
            print("\n🎯 Memulai Hybrid Mode...")
            
            print("Fase 1: Mengambil data dasar + logo dari kartu lowongan...")
            all_jobs = scraper.scrape_multiple_pages(
                "https://www.loker.id/cari-lowongan-kerja/page/1", 
                start_page=1, max_pages=30, target_jobs=TARGET_JOBS, get_details=False
            )
            
            print(f"\nFase 2: Mengambil detail lengkap untuk 50 lowongan teratas yang ditemukan...")
            selected_jobs_for_details = all_jobs[:5] # Ambil 50 lowongan pertama

            # Buat map untuk memudahkan update data asli di 'all_jobs'
            job_link_map = {job['link']: job for job in all_jobs if job['link'] != 'N/A'}

            for i, job_stub in enumerate(selected_jobs_for_details):
                if job_stub['link'] != 'N/A':
                    print(f"  📄 Mengambil detail job {i+1}/50: {job_stub['title'][:50]}...")
                    job_details = scraper.get_job_details(job_stub['link'])
                    # Update data lowongan asli dalam list 'all_jobs'
                    if job_stub['link'] in job_link_map:
                        job_link_map[job_stub['link']].update(job_details)
                    time.sleep(1) 
            
            filename = 'loker_jobs_hybrid_with_logos'

        elif mode == "4":
            print("\n📈 Memulai Extensive Mode...")
            
            print("Fase 1: Mengambil data dasar + logo dari halaman utama...")
            all_jobs = scraper.scrape_multiple_pages(
                "https://www.loker.id/cari-lowongan-kerja/page/1",
                start_page=1, max_pages=40, target_jobs=TARGET_JOBS, get_details=False
            )

            # Lanjutkan dengan kategori jika target belum tercapai
            if len(all_jobs) < TARGET_JOBS:
                remaining_target = TARGET_JOBS - len(all_jobs)
                print(f"\nFase 2: Mengumpulkan {remaining_target} lowongan dari kategori populer...")
                jobs_categories = scraper.scrape_multiple_categories(target_jobs=remaining_target, get_details=False)
                all_jobs.extend(jobs_categories)

            # Lanjutkan dengan kata kunci pencarian jika target masih belum tercapai
            if len(all_jobs) < TARGET_JOBS:
                remaining_target = TARGET_JOBS - len(all_jobs)
                print(f"\nFase 3: Mengumpulkan {remaining_target} lowongan dari kata kunci pencarian...")
                jobs_search = scraper.scrape_with_search_terms(target_jobs=remaining_target, get_details=False)
                all_jobs.extend(jobs_search)
            
            filename = 'loker_jobs_300plus_with_logos'

        else:
            print("❌ Pilihan mode tidak valid. Menggunakan Fast Mode sebagai default.")
            all_jobs = scraper.scrape_multiple_pages(
                "https://www.loker.id/cari-lowongan-kerja/page/1", 
                start_page=1, max_pages=50, target_jobs=TARGET_JOBS, get_details=False
            )
            filename = 'loker_jobs_fast_with_logos'
        
    except KeyboardInterrupt:
        print("\n\n🚨 Scraping dihentikan secara manual!")
        print("Mencoba menyimpan data yang sudah terkumpul...")
    except Exception as e:
        print(f"\n❌ Terjadi error tak terduga selama scraping: {e}")
        import traceback
        traceback.print_exc() # Cetak full traceback untuk debugging
    finally:
        # Bagian ini akan selalu dieksekusi, baik ada error atau tidak
        if all_jobs: # Pastikan ada data yang terkumpul sebelum menyimpan
            print(f"\n--- Proses Penyimpanan & Analisis Data ---")
            print(f"Total pekerjaan yang terkumpul sebelum deduplikasi: {len(all_jobs)}")
            
            # Menghapus duplikat
            seen = set()
            unique_jobs = []
            for job in all_jobs:
                # Menggunakan kombinasi judul, perusahaan, dan lokasi (semua huruf kecil) sebagai kunci unik
                key = (job['title'].lower(), job['company'].lower(), job['location'].lower())
                if key not in seen:
                    seen.add(key)
                    unique_jobs.append(job)
            
            print(f"Total pekerjaan unik setelah deduplikasi: {len(unique_jobs)}")
            
            # Menyimpan data
            scraper.save_to_file(unique_jobs, filename)
            
            # --- Statistik dan Analisis Hasil ---
            print(f"\n=== RINGKASAN ANALISIS HASIL ===")
            companies = [job['company'] for job in unique_jobs if job['company'] != 'N/A']
            locations = [job['location'] for job in unique_jobs if job['location'] != 'N/A']
            job_types = [job['employment_type'] for job in unique_jobs if job['employment_type'] != 'N/A']
            education_levels = [job['education'] for job in unique_jobs if job['education'] != 'N/A']
            experience_levels = [job['experience'] for job in unique_jobs if job['experience'] != 'N/A']
            
            print(f"📊 Total Pekerjaan Unik: {len(unique_jobs)}")
            print(f"📊 Jumlah Perusahaan Unik: {len(set(companies))}")
            print(f"📊 Jumlah Lokasi Unik: {len(set(locations))}")
            print(f"📊 Jenis Pekerjaan Teridentifikasi: {len(set(job_types))}")
            print(f"📊 Tingkat Pendidikan Teridentifikasi: {len(set(education_levels))}")
            print(f"📊 Tingkat Pengalaman Teridentifikasi: {len(set(experience_levels))}")
            
            # Lowongan dengan detail lengkap (dari Complete/Hybrid Mode)
            jobs_with_profile = [job for job in unique_jobs if job.get('company_description', 'N/A') != 'N/A']
            jobs_with_full_desc = [job for job in unique_jobs if job.get('full_description', 'N/A') != 'N/A']
            
            print(f"\n📊 Lowongan dengan Deskripsi Perusahaan: {len(jobs_with_profile)}")
            print(f"📊 Lowongan dengan Deskripsi Lengkap Pekerjaan: {len(jobs_with_full_desc)}")
            
            jobs_with_logo = [job for job in unique_jobs if job.get('logo_url', 'N/A') != 'N/A' or job.get('company_logo_url_detail', 'N/A') != 'N/A']
            print(f"📊 Lowongan dengan Logo Perusahaan: {len(jobs_with_logo)}")
            
            # Top 10 Lokasi
            top_locations = Counter(locations).most_common(10)
            print(f"\n📍 10 Lokasi Terpopuler:")
            for loc, count in top_locations:
                print(f"    - {loc}: {count} pekerjaan")
            
            # Top 10 Perusahaan
            top_companies = Counter(companies).most_common(10)
            print(f"\n🏢 10 Perusahaan Terpopuler:")
            for comp, count in top_companies:
                print(f"    - {comp}: {count} pekerjaan")
            
            if len(unique_jobs) >= TARGET_JOBS:
                print(f"\n✅ SUKSES BESAR! Berhasil mengumpulkan {len(unique_jobs)} pekerjaan unik (Target: {TARGET_JOBS}).")
            else:
                print(f"\n⚠️ Selesai. Terkumpul {len(unique_jobs)} pekerjaan unik (Target: {TARGET_JOBS}).")
                print("Tips: Jika target belum tercapai, coba jalankan mode Extensive atau tingkatkan 'max_pages'.")
                
        else:
            print("\n❌ Tidak ada data yang berhasil dikumpulkan.")
            
        scraper.close() # Pastikan WebDriver ditutup di akhir
        print("\n--- Proses Selesai ---")

if __name__ == "__main__":
    main()