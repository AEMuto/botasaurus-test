import re
from botasaurus.browser import browser, Driver
from botasaurus.request import request, Request
from botasaurus.soupify import soupify
from datetime import datetime

review_default_result = {
    "response_text_date": None,
    "text_date": None,
    "translated_text": "",  # review text if exists
    "translated_response_text": "",  # review text if exists
    "token": "",  # pagination token
    "review_id": "",  # review unique id
    "retrieval_date": "",
    "rating": 0,  # float usually 1-5
    "rating_max": 0,  # float usually 5
    "relative_date": "",  # string containing the localized relative date
    "likes": -1,  # review likes if exists
    "other_ratings": "",  # other ratings such as rooms, service, placing, etc
    "trip_type_travel_group": "",
    "user_name": "",
    "user_profile_photo": "",
    "user_is_local_guide": None,
    "user_reviews": "",  # total number of reviews made by the user
    "user_photos": "",  # total number of photos added by the user
    "user_url": "",
    "text": "",  # review text if exists
    "response_text": "",  # owner response text if exists
    "response_relative_date": "",  # string containing the localized relative date
    "errors": [],  # list of errors parsing review
    "html": "",  # raw html of the review
}


@browser
def scrape_google_reviews(driver: Driver, data):
    # Visit the Google Maps location
    # url = "https://www.google.com/maps/place/H%C3%A9bergement+insolite+Broc%C3%A9liande-Location+Tiny+house+Bretagne/@48.0879016,-2.3679086,17z/data=!4m9!3m8!1s0x480e4b10a14f3d2b:0xfa7959c5b2fdf353!5m2!4m1!1i2!8m2!3d48.0879016!4d-2.3653283!16s%2Fg%2F11y35pv500?entry=ttu&g_ep=EgoyMDI1MDkyNC4wIKXMDSoASAFQAw%3D%3D"
    url = "https://www.google.com/maps/place/Mus%C3%A9um+d'Histoire+Naturelle/@47.2112639,-1.5721031,14.96z/data=!4m6!3m5!1s0x4805ec035b6232af:0x8b261ab2daca076b!8m2!3d47.2125419!4d-1.5647679!16s%2Fm%2F0807kzm?entry=ttu&g_ep=EgoyMDI1MDkyNC4wIKXMDSoASAFQAw%3D%3D"
    driver.google_get(url)
    driver.short_random_sleep()
    # Click "Tout Refuser" button
    driver.click('button[aria-label="Tout refuser"]')
    # Wait for the page to load completely
    driver.wait_for_page_to_be(url)
    driver.short_random_sleep()
    # Click on the 3rd button inside the div with role="tablist"
    driver.click('div[role="tablist"] button:nth-of-type(3)')
    # Wait for the reviews to load
    driver.wait_for_element("div[data-review-id]")
    
    # Click all "expand review" buttons to show full review text
    expand_buttons = driver.select_all('button[jsaction*="review.expandReview"]')
    print(f"Found {len(expand_buttons)} expand buttons")
    for button in expand_buttons:
        try:
            button.click()
            driver.short_random_sleep()
        except Exception as e:
            print(f"Could not click expand button: {e}")
    
    # Get all the visible reviews - select only containers with aria-label (the outer ones)
    reviews = driver.select_all('div[data-review-id][aria-label]')
    print(f"Found {len(reviews)} reviews")
    
    # Extract serializable data from each review element
    reviews_data = []
    for i, review in enumerate(reviews):
        # Start with default structure
        review_data = review_default_result.copy()
        
        try:
            review_data["html"] = review.html  # Save raw HTML for debugging
            # Basic info
            review_data["review_id"] = review.get_attribute("data-review-id")
            review_data["retrieval_date"] = datetime.now().isoformat()
            
            # User name from aria-label
            review_data["user_name"] = review.get_attribute("aria-label")
            
            # User URL from reviewer link
            user_link_elem = review.select('button[data-href*="/contrib/"]')
            if user_link_elem:
                review_data["user_url"] = user_link_elem.get_attribute("data-href")

            # User avatar - corrected selector
            user_avatar_elem = review.select('button[jsaction*="review.reviewerLink"] img')
            if user_avatar_elem:
                review_data["user_profile_photo"] = user_avatar_elem.get_attribute("src")
            
            # User reviews and photos from RfnDt class
            user_stats_elem = review.select('.RfnDt')
            if user_stats_elem:
                stats_text = user_stats_elem.text
                print(f"Stats text for {review_data['user_name']}: {stats_text}")
                
                # Check for Local Guide
                if "Local Guide" in stats_text or "Guide local" in stats_text:
                    review_data["user_is_local_guide"] = True
                else:
                    review_data["user_is_local_guide"] = False
                
                # Extract numbers from different formats:
                # "Local Guide · 457 avis · 2 055 photos" or "4 avis · 4 photos"
                review_match = re.search(r'(\d+(?:\s\d+)*)\s*avis', stats_text)
                photo_match = re.search(r'(\d+(?:\s\d+)*)\s*photos', stats_text)
                if review_match:
                    review_data["user_reviews"] = review_match.group(1).replace(' ', '')
                if photo_match:
                    review_data["user_photos"] = photo_match.group(1).replace(' ', '')
            
            # Rating from span with role="img" and aria-label containing stars
            rating_elem = review.select('span[role="img"][aria-label*="étoile"]')
            if rating_elem:
                aria_label = rating_elem.get_attribute("aria-label")
                print(f"Rating aria-label: {aria_label}")
                # Extract rating from "4 étoiles" format
                rating_match = re.search(r'(\d+(?:\.\d+)?)\s*étoile', aria_label)
                if rating_match:
                    review_data["rating"] = float(rating_match.group(1))
                    review_data["rating_max"] = 5.0
            
            # Relative date from rsqaWe class (corrected from xRkPPb)
            date_elem = review.select('.rsqaWe')
            if date_elem:
                review_data["relative_date"] = date_elem.text.strip()
            
            # Review text from wiI7pd class (first one is the review text)
            text_elems = review.select_all('.wiI7pd')
            if text_elems:
                review_data["text"] = text_elems[0].text.strip()
            
            # Trip type and travel group using jslog attributes for stability
            trip_info = []
            
            # Look for elements with jslog="126926" (stable identifier for structured data)
            structured_data_elements = review.select_all('[jslog*="126926"]')
            for elem in structured_data_elements:
                elem_text = elem.text
                if "Type de voyage" in elem_text:
                    if "Vacances" in elem_text:
                        trip_info.append("Type: Vacances")
                elif "Groupe de voy" in elem_text:
                    if "Famille" in elem_text:
                        trip_info.append("Groupe: Famille")
                elif "Visité" in elem_text:
                    if "Week-end" in elem_text:
                        trip_info.append("Visité: Week-end")
            
            review_data["trip_type_travel_group"] = "; ".join(trip_info)
            
            # Other ratings using jslog for stability
            other_ratings = []
            for elem in structured_data_elements:
                elem_text = elem.text
                if re.search(r':\s*\d+', elem_text):  # Contains ": number"
                    # Clean up the text to extract just the rating part
                    clean_text = elem_text.strip().replace('\n', ' ')
                    if any(keyword in clean_text for keyword in ['Chambres', 'Service', 'Emplacement']):
                        other_ratings.append(clean_text)
            review_data["other_ratings"] = "; ".join(other_ratings)
            
            # Visit date from PIpr3c class
            visit_date_elem = review.select('.PIpr3c')
            if visit_date_elem:
                review_data["text_date"] = visit_date_elem.text.strip()
            
            # Owner response from CDe7pd section
            response_section = review.select('.CDe7pd')
            if response_section:
                # Response date from DZSIDd class
                response_date_elem = response_section.select('.DZSIDd')
                if response_date_elem:
                    review_data["response_relative_date"] = response_date_elem.text.strip()
                
                # Response text (second wiI7pd in the response section)
                response_text_elem = response_section.select('.wiI7pd')
                if response_text_elem:
                    review_data["response_text"] = response_text_elem.text.strip()
                    
        except Exception as e:
            review_data["errors"] = [str(e)]
            print(f"Error parsing review {i}: {e}")
        
        reviews_data.append(review_data)
    
    # Save the data as a JSON file in output/scrape_heading_task.json
    return {"reviews": reviews_data}


# Initiate the web scraping task
scrape_google_reviews()