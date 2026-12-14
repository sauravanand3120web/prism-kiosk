import io
import unittest
from PIL import Image, ImageDraw, ImageFont
from kiosk.ocr import image_to_text, OCRError, tesseract_available

@unittest.skipUnless(tesseract_available(), "Tesseract executable is not installed")
class OCRTests(unittest.TestCase):
    def test_extracts_clear_english_text(self):
        image=Image.new('RGB',(1600,500),'white')
        draw=ImageDraw.Draw(image)
        font=ImageFont.load_default(size=52)
        draw.text((60,100),'PRISM Kiosk originality document test. This is a sample academic paragraph.',fill='black',font=font)
        buf=io.BytesIO(); image.save(buf,format='PNG')
        result=image_to_text(buf.getvalue())
        self.assertIn('PRISM',result.text.upper())
        self.assertGreater(result.mean_confidence,30)

    def test_rejects_non_image_bytes(self):
        with self.assertRaises(OCRError): image_to_text(b'not an image')

if __name__=='__main__': unittest.main()
