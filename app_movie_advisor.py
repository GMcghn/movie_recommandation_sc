
print("hello")

from urllib.request import urlopen
from bs4 import BeautifulSoup
import requests
import pandas as pd
import csv

# url = "http://olympus.realpython.org/profiles/aphrodite"
url = "https://www.senscritique.com/searchUser?query="
# url = "https://www.senscritique.com"
headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
# html = urlopen(url)

           
r=requests.get(url, headers=headers)
soup1 = BeautifulSoup(r.content, 'html5lib')

print(soup1.prettify())