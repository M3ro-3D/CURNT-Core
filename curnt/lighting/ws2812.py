from curnt.lighting.addressable import AddressableLighting
class Ws2812Lighting(AddressableLighting):
    def __init__(self,config): super().__init__(config,'ws2812')
