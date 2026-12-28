"""Shared CURNT Tufty look and feel for Badgeware 3.1.1.

A single implementation of the MUSIC REMOTE layout and branding, used
unchanged by MUSIC REMOTE, PRINT MONITOR and ROOM CONTROL.
The CURNT wordmark is an image rasterized from the authentic Sora-ExtraBold
(800) outlines; the M3RO mark is byte-identical to the MUSIC REMOTE original.
No font files are shipped to the device.
"""
import binascii
from picovector import vec2

# Calibrated physical bottom-key centres on the 320x240 LCD (rc80).
# All CURNT Tufty apps use the same anchors for labels and callouts.
CONTROL_A_X, CONTROL_B_X, CONTROL_C_X = 55, 156, 260
# Do not flash the WLAN page for a normal brief Badgeware app switch.
# This is only a threshold for showing an *ongoing* wait, never a minimum
# duration once the connection is ready. No HOME launcher changes required.
STARTUP_SPLASH_GRACE_MS = 1800

_BG=(18,18,18)
_SORA_WORDMARK=(
    b'iVBORw0KGgoAAAANSUhEUgAAAQAAAAA0CAIAAADqjHE+AAANhklEQVR42u1de1BTRxe/ITQ3hqcm2AYqEjCd8pIWC1qkDAVsi1Ka'
    b'6sBUQ0BDix0tVCVSygyoUCVABxgFbMZaJkWkwOCQEkBhsC3hEWtFo0hRFAqOaCJqoQGJhPD9QccykOzN20/u/f2Ze+6ezdk9u3vO'
    b'nnMubtmyZRAGDGiFBSYCDGiGpSEvwzBsa2trZWUFw7BCoVAoFDKZbHp6GhMrhsWpADAM+/v7v/POO35+fq6urk5OTjgcbi6BUqkc'
    b'Hh7u6emRSCTnz5/v6upSqVSLRlh2dnYuLi56vKhUKsfGxsbGxkZHR7E5938FnJY2gJubG5vNjo6O1slmePDgQVVVFZ/Pv337th6d'
    b'Kysr8/DwABCwWKyenh7tGwwKCiooKAAQtLa27t27V9PTTZs2/fjjj4aIW6lU9vb2SiQSiUTS2tra19enXzsJCQk7d+7U9S2xWLx7'
    b'924tiT09PcF/NjQ09O+//573Y2BgYFFRkRkmbmpq6tmzZ82xA7z66qupqanR0dF4PF7X1h0cHHbv3v3555+fOXMmOzt7cHBQp9ep'
    b'VCp4xSUQCDo1SCKRwA329vaadsO1tPTy8vLy8mIymRAEXbp0qaKioqamZmxsTKd27O3t9diLnJ2dc3NztRwFAoEAZqF2PpBIpBUr'
    b'VphBAaytrU1uBONwuPj4+Pb29q1bt+ox++dKKioqqr29PTEx0cICM7v/w5o1a7799tuurq6EhAQzSMbCwiI2NhYTu1YKYGVlxefz'
    b'c3NzjaVqS5YsOXjw4OnTp+3s7DC5z8XSpUuzs7Nra2spFIqpebFYLBiGMZkjKACZTG5oaNi0aZPR+W3YsEEgEJhhpF84rF+//uzZ'
    b's05OTiblQiaTP/roI0zaIAWwt7evqanx8vIyEUtvb+/q6mpjbSyLCTQarbKy0srKyqRcPv30U0zUGhUAj8efOHHC29vbpFxXr179'
    b'3XffzXOhYoAgyN3dPSsry9SGxxtvvIGJWr0CcDickJAQMzAODw/fvn07NgALERsba+oFKD4+HpOzGgXw8PAAeMGNjgMHDixfvhwb'
    b'g3nA4XDae+vVYmJi4uHDhwCCzZs3L126FBM1NO8egMvlvvTSS9q8plQqOzs7m5ube3p6ZDLZ+Pg4iUSiUCi+vr4hISEBAQHaHG9s'
    b'bGz27t379ddfLxpp1tfXq/UzWlpakslkf39/NpsdFBSE2M6HH36YnJw8Pj6uXzdaWlq4XG5bW5umUSASiUwm0xQ3VjKZrKmpCdHU'
    b'odPpAIKBgQHEK8J79+4ZWQGCgoLWr1+v5TAfOHBgYGBg4aPW1tbCwkI3N7fMzMwPPvgAsamYmJjc3NzHjx8v7mVGqVRKpdK6urq6'
    b'urq4uLi8vDzwvQqRSFy3bl1LS4veHHt7e8Vi8dtvv62JYMeOHSUlJUYPVLly5crWrVvBNHv27ElPTwcQCAQCUxtCao5Au3btQqRW'
    b'qVQpKSmxsbFqZ/8z3L59m8lkcjgcxMA4Eom0efNmVO25fD6fy+Uikr355psGMjp58iTgqYuLi3mMvRfDBnB0dNRGHBwOByzWuSgt'
    b'LdXGokChW7q4uBhxB6fRaAZyEQqFYC6YKfyfAkRERCAGOwiFQj6fr1Pr5eXlNTU1YBo/Pz+03U0qFIpz586BaQw3Uqempk6dOgUg'
    b'2LBhg6urK6YA/8oCccz279+vB4Ps7GzwQYhAIPj4+KBN7jdu3EA8HBrOpbS0dGpqStNTHA6HhQZZQBCEx+PXrl0LpqutrZXJZHow'
    b'GBgYuHjxIphm1apVaJP7xMSEGbhIpdLGxkYAAYvFWrJkCZoVwBKCIDqdjnj9Xl5erjePwsJCgDsCgqA7d+6gTe6I0VByudwojE6e'
    b'PBkZGanpqb29PYPBqKioQLUCvPbaa4inyUuXLunNo7m5ubm5GbO35lk+YIKFuSb6oa2t7c8//3R3d9dEkJCQgGYFsIAgCDGD4fr1'
    b'65OTk9isNRZWrFiB6HO7deuWsdiVlpYCnq5evdrX1xfVCoCY5ahrJhcGsNFfUlKCmMvW3d1tLI6VlZX//PMPgADN/lALCIIQzSBd'
    b'E/YwaAKdThcIBAEBAWCy8fHx9vZ2YzGVy+VVVVUAgo8//hi1GRqWEARZWiJkBoPXDwzP4OzsHBcXt/B3IpHo4ODg5+cXEBCgTepj'
    b'fX39kydPjNix77//ns1mawoNgmF427ZtR48eRakCIAYsoNxTpj28vb3z8/MNbGR6erqwsNC4Hbt582ZHRwcg1ovNZhcXF6OwppMF'
    b'BEGIiw2WxWtO8Hg8xGsy/TYBsF0eFhaGUhsAHDsOQdDLL7+MzUvzQCwWZ2ZmmqLlhoaG4eFhzBRWowCITh4fHx9DyqJg0BKXL1+O'
    b'iYkBBC8YAqVSWVZWBiAICQlxc3NDow1w9epVMJG1tfXrr79+/fp1vdm4u7uDHX+9vb0KhWLejwt/mQdd88dtbGzABMY1PXVCWVlZ'
    b'WlqaSUMk+Hz+vn37NOU84XC47du3gyP1F6cCDA0NDQ0NOTs7A+i2bNmitwKQSKSWlhZwyCeNRls43RFnA5lM1qkniDcez0UBuru7'
    b'MzMzDUl/0RJSqbS+vp7BYGgiYDKZR44ceY6rwPM5AkEQ1NbWBqZjsVhEIlE/HuHh4eDZPzw8rPaqQSqVIp7NdOoJYjWE+/fvm3kA'
    b'5HL5li1bzDD7ZwFO57Czs0NbftK/CiASiRDXTg6HowcDPB6PmBYjFovV/j40NAR+8b333tO+tgoMw8HBwWCau3fvmnkArK2twfV6'
    b'jYuOjg7wTv7ZZ5+hUQHOnTuHGO2TlJQEDupUi/T0dEAk1ix++eUXtb8jHro8PDy0d9598skniEUoDLFzIAhqampyWwDExWXjxo3b'
    b'tm0z25CDQ4O8vb3feustdNkAEASNjo7+/PPP0dHR4LX89OnTMTExWt7S43C4lJSUL774AkymUCjq6+vVPurq6kLkUlBQEBwcPDIy'
    b'Aiaj0WgHDx4E0zx9+vTatWuGSHNqamphFGdSUpJIJAJXwsvJyRGLxf39/WYY8qqqqoyMDFtbW00E8fHxf/zxx4s1j/F4/I4dO8A0'
    b'165du3DhgnoFgCCoqKgoKioKfKKwtbWtrq7Oycnh8XjgHWPVqlVHjhwJDQ1F7LpAIND02Yh79+51d3eDizRSqVShUMhkMgGfIPDx'
    b'8Tl16hRgyGfR2dlpiqDXoaGhrKysnJwcsJ+guLg4IiLCDHex4+PjlZWVgKMOg8HIyMh4wRZyS0uwhCEIOn78+EIFsJi7+wsEAm1O'
    b'0hkZGRcvXkxLS/P39593P+Dk5MRgMMrLy9vb27WZ/SqVClydpq6uDrEROp0uEony8vLWrVs319kKw3BgYODx48ebmpocHR0R29G0'
    b'ERmOH374AXHb9Pf337Nnj9lM4ZmZGU1PCQTC7OcLUHQEenZeDwsL06ZsraOjY3JycnJy8szMzMOHDx8/fkwgEMhksq4lbysrK8HH'
    b'7rKyMg6Hg1iuC4ZhNpvNZrMVCsWjR4/kcrmNjc2yZcu0/4LGxMREdXW1iaSsUqkSExNFIhH44iIlJeXXX381JPdIS/T19YlEIkCJ'
    b'rvj4eCqViiIjeBbDw8OIB+WFB30KhUKn01euXKnr7B8ZGTl06BCYRiqV/vTTT9q3CcMwlUql0+mvvPKKTt+PKS0tNWnU9+DgYHZ2'
    b'NuI+zuPxTF0d+tkmAF7gUFJE2mLhPDhz5owZGKtUqqSkpAcPHiBScrlcYyXIasKjR4/M4Ivk8XiaHL46GetGQWNjIwpTsZEVAIKg'
    b'xMTEjo4OUzPOyspCrI0zi/v376emppq0M/v37zdDeUaVSvXll18i2tlsNvv99983dWemp6fBoUHoVYDJycmYmBhtXJB6Iz8/X6f0'
    b'i4qKCrD32hAcO3astrbWPOK+desWorMCgqCjR486ODiYujN8Ph8x2gqNCgBB0OjoaGRkZENDg9H5KZXKtLS0w4cP6/riV199Bc7r'
    b'03sSINohxkVRUdHvv/8OpqFQKEVFRab+gMjIyIhQKMQUQD2ePHkSFxeXnp5uxEXir7/+YjAYPB5Pvy17165deXl5xvKUT01NHTp0'
    b'aN++fQCHoOmMH0SphoWFsVis52sKo1oBZoeqpKTk3XffPX/+vIFsJiYmCgoKAgMDOzs79W5kZmaGy+VGRkYa/jXfq1evhoeHP68s'
    b'2L6+vry8PESyw4cPmzpA/8KFC4jB8OhVgFncuHEjKipqNmJRj3LyIyMj+fn5vr6+33zzjVHibMVicVBQUGJiok7fiJ879Xfu3Bka'
    b'Gnr58uXnKPdjx45duXIFTEMikU6cOKHlJ0v0humMqxcCOMQQ+bmg0WgRERHBwcFr164FZMqrVKqbN292dnY2NjaKRKKnT5+aqPdr'
    b'1qzZuHFjcHCwp6cnYKIoFIru7u7ffvtNKBRKJBK92VEoFE9PT7C2ax9OR6VSEWvyQRAkkUgWxhe5uLisXLnSKN0gEomIlWHVoqOj'
    b'Q7/kNRcXF3A12IGBAUBgi/qF3MICsdbY4ODgwg/P6KYAc/k5OTm5ubk5ODiQSCQ7OzuFQjE5OSmTye7evdvf329qz/08wDDs6urq'
    b'7Oy8fPlyAoFgbW0tl8sVCoVUKr1z505/f7/plBADinYADBhQZwNgwIApAAYMixP/A4VEQvlawOWVAAAAAElFTkSuQmCC'
)
_MERO_MARK=(
    b'iVBORw0KGgoAAAANSUhEUgAAACkAAAAUCAIAAACf5oPSAAABnUlEQVR42sVWvYoyQRCc3mlhBX9QwdzYSEyMDH0Jn8HUTAMzBV/B'
    b'NxJB2MR0YzHZYGW7py4Ybu84f877bo6vomVm2Oqu7poeAwBAURQAFotFu93udrvtG/jF7XYL4Hq9AkjTtNfrpWkKQFXxc7B5ACIq'
    b'vwGYP8BD7hf5REREnHNRFAXgVtXBYLBer51zREREs9nsdDrd1abT6TBzsLwBtFqt4XBYrtRqtVsZiKgoitVq1Wg0fJRhNBcRVVXV'
    b'KIqISFXvJi0iu90ucL2JyFprjPHcT3JiZiICICKvUr7XiH/ZqyLiufv9frPZBPAoUL+VZdnxeAzD7bVR1c1mMxqNvj2cJMl4PPbh'
    b'ciiz5nnunFNVX6y79rHW5nn+EbT5fwiWdxzHURQ9uWH8VhzHIbmdc8aY+Xz+Yq+Vl+ZvuUuPJUkSxmN+NPnp5H/9xGP/YMtn3Mxs'
    b'rS079m7rAmDm6XQa8k4losvlst/vy1mSZdlt9gAqlcpyuazX68H63Fp7OBwmk8kXJW7lBXA+n6vVarAZ+qO3AzMzc2DuP3qrfMYb'
    b'YIcjIYbKvS4AAAAASUVORK5CYII='
)
def _rect(screen, shape, x, y, w, h, ink):
    screen.pen=ink
    screen.shape(shape.rectangle(x,y,w,h))


def _text(screen,image,rect,font_obj,vector,s,x,y,w,h,size,ink,align):
    screen.font=font_obj
    screen.pen=ink
    area=rect(x,y,w,h)
    old=screen.clip
    screen.clip=area
    try:
        screen.text(str(s),area,size if vector else 1,align=(align,image.MIDDLE))
    finally:
        screen.clip=old


SPLASH_COLORS = {'music':(18,133,62), 'room':(8,124,169),
                 'print':(196,84,13), 'timer':(134,31,45)}
# Embedded approved splash marks; independent of Badgeware filesystem mounts.
_COLORED_SPLASH_MARKS = {
    'music': (
        (
            b'iVBORw0KGgoAAAANSUhEUgAAAQAAAAA0CAIAAADqjHE+AAAOh0lEQVR4nO2dd1wU1xbH7/Zll7ZUqdIVBGkiBpUn2BEFJRoN'
            b'ihVN9GnsT000xRhR89RnjbEgUWNPJICiBgsgggaQotKr0ju7wC7L7PtDPxZg78zOzqwu7PfDXzO/OeewO3dn7p1zzlB0dngD'
            b'FSr6K9QPHYAKFR8SujwHs+hMTRaXy1Bj0ZlCsUjYJarhN3RJEKKCU6GCbGQbACw6c7ip4+iBrh4mQ6x0TE00DSiA8q5AjHRV'
            b'tNY+qynKqMq9U/QorSIH6UPjQYutbqFtguNAMSJuEfJbhILmDj7hUamQBwrGOYC1jtkit4BZThN11DSxW68VNF7KvhWRHlXY'
            b'UI4juDOf/uhgYA0RzLvy9bOaIuwGvS3c9/mthwjiS9LWXN8jbe+UQaN/C/oRu7ueiJGunLrijMq8jKq8+JLU/PoyfHaWegQt'
            b'8/hU1qOSyzNXRO3EKB5iYP3bp7B/duyppU0drd02jhroesh/s6yB4WDTrf2x+Uny20G/AphqGm7yXjjLaSKNIvOEQZ/LW+H5'
            b'2RfDZ/7xNG5n/MnSpkqZDjfS0LfQNoYImDSGTAY5DBbcYA63RCaDskKn0hwNbBwNbIKd/QAAqRXPzmfGXn36d4tQIJMdbbYG'
            b'/B/pFXOtAbsTTmP8Fpg0BtwFjdrL+cBhsM20DGUNDAfqTA4hdmDnNAVQFrtPf7D09Jyhk3Gc/W+gUagzHcc/CD29csQcqhx2'
            b'+h7uxg4/T1qbtvzCUo8gBXwyVAo1xMWfbC/KhdQPnctUiwjavnviaqKGmhqD/Z3vF7/P2qnFVifEYJ+Bp6a5c/yqa8H79Lg8'
            b'sn3Nc5nKojPJ9qJE9D4AdDla10MOTRk0mnB/461HRAb/TwHftNIx0twlNuSwiaYBqV50OVoBg8eQ6kK56GUAaLM1rs7Z62hg'
            b'Q5JLJ0Oby7P3EHVh6UtY8kwufraby1Qj1cuSYdNJta9cdB8ANAr1eOA2J0Oyzv5XDDW0/WXa192WUFUAAOz1LbePXUGqC3dj'
            b'BxejQaS6UCK6D4D1o+b7Wg1XgOPJdqMWuE1TgCOlI8TVn+wfoMXuqovAa94bAA4GVmtGzlWY7299lhlwdRTmTlmgAMoKz9ny'
            b'WGjr7Khva4YIZjj48mR5ntOHee85QNiErxhUTM+GxUjXw7KM24XJz2qKagQNAlE7h8nW4/DcjO19rTy8zJ2x3N5osLhrvOZu'
            b'vn0AZ+wfHzG5CSFXv+m5nU6l6XK0h5s6LnIL8LZwR7UzdbD3ulg1gagdXxhxhSlhCeGJoeHSvgU2nRU81O9QygV89iHUCBpu'
            b'FTyEayx5Jra65hBBceNL1EeEla11MgfXG29Pd28L95HmLliOiclN+PbO0eLGlz13xZek7k86a61j9sPY5ZNsvVBNzXWZsjvx'
            b'dGN7C+aAlRIx0lXNr4/KuR+Vc3++69Q9k9bCn6uw6awRpk5xRY9we8ypLU4uz/rEbKg0wUL3gCOPLhGeqPKkMnfOpU1wzWqv'
            b'uVvHhEIEkc/vbr93nNC4pPL2a1juOQtVjUiQjTf3h1z9ptez/w2FDeXBlzevj92LmhjHYbBnOIzFGGvfICI9Kiz+FKrM1dhe'
            b'TkcnU/+E7LXQNva18pDTRR/g9QAw1tDHMvddH7sX/rG+S3haJCSv5g0B9mMwGuwzHE65iHoFt+TJnOnQjeiceLgX1VQYvBkA'
            b'/oO9UZMdonPjI9KjZLJ+LuP61adxcI2HyZD+9mxSKBbdLEBJ5JJ/ktqJiM9mxEAE421GWOmYyulF2Xl90o+3HgHXCcWiDbH7'
            b'cDjYGX8SfiPEpDGcB9jhsKzU5NaVwAUcOlt+L+FpkZ2IWNpeCqCoUoOoAAAahepp6gTXXXt+t0bQgMNBcePLxy+ewjU2OmY4'
            b'LCs1baIOBXip5tffyEuECOa5+KsxCBhpygsdAGCrNxD18fu5jOu4fexPOvuJuTNEUN5Sjdu4koKaDcUXtRHi6GTqtWnSk3+0'
            b'2RqB9j7nM28Q4ksZoQMA7HQHwkWdiDi14jluH7cLk28XJuM+vE/iYTIELuhZa4KPxNL057XF9vqW0gRLPYL68wCgAgBQKxie'
            b'Vhd2iIUKiadfYKZliLoEWdDwgih34WmRkL1DDW3d5F5yVV6oAADUKkdZK7lUQGDSGEemfo1ay5ZdnU+Ux4tZN1uhFWeL3QOJ'
            b'8qV0UAEAqNOgFqGqlJsYbHXNI4P3e0FnRAAAgaj9QVkGUU75orZL2bcggun2vv22QoMOAKBTaXBRq5CYCVmfx1zbaL7r1J7b'
            b'2XSWPpfnYTLEy9wZS+ljTF5CeyeRy0QnUv9c5B4oLTWIRWd+7jTpQPJ5Aj0qC3QAQBeCkrCgxmApJBilx8nQZu9kWNcJLHRJ'
            b'kP1J5wiJ5w15daVJZRmQXK9F7tMPp1zshz2dqACAdrQJrqqKV5Ece3QF9TEZDk78A8thMdMyHIf2MLRPQgUA1Lc1wUWG6rqK'
            b'iEUFAMnlWT/cPUaG5et5CRWttRDB4n5ZKkkFGBZ5nAfYydMWRQVG0itz5l7ZAklekAcx0nXmSTRE4GvlYd3/HsnTAQCZVXlw'
            b'kTqTM1jf8mlNIW439vqWTBos4y2nrlgoFnXbKBR3ws1yGbLVj2uwuHABsVNPmTjzJHrL7YNtZAYQkR61duQ8aTVPFEBZ4Dpt'
            b'a9xh8gL4CKEDAMqaq8qaq8y1BkB0QUPG4R4AHAY7buGv8JRPy//69RwAbZ0oJVG6HG2ZItFR04ILUKdDZJBdU/DDnWPylL9g'
            b'pJpfH5ObEGjvI00Q7Oz3U/zJD/groHhe39gklqbDdfNc/Nl0nGtBk+1Gws/+itbaXnsDVvPr4ZadB9jKFAlqN4QqggrtsMMX'
            b'tQWdX6+As/8V8HIOLbb6DAdfxUTykfB6ACSUpMF1Omqa60eF4HBAo1DXeM2Da5LLM3vdXtZcBT9wgo0X9t4qLDpzjOUwuOZl'
            b'Sw1Ga0ShzuTsm7xOYe6SyjLgV/LQYUEKC+Zj4PUAuFmQhJrts+qTzyE1ptLY6rMUkon1irtFj3vdjnrT5WBgNc7aE2Mks50m'
            b'ojahkGeeAwC4VfDQeq9/tz/UHxc/u9GfD50sj1+ZgKcGORnaDDNxUFgwH5zX86HmDv5fOfdnOU6ASGkU6u+zwuZe3vKg7AkW'
            b'0xRA2Th6wb9HoHT4EIpFMXkJve5Kw5CCus9vw5hTS+oEjXCZJc/kO98v4RpRV2dWdQGqRwidXeKeWZyrYnYlhIbDO+Htmrg6'
            b'+UVWEXEJcBAuZd/a5rNMU/p6wGL36f+8fKaASAiERqEuRMtoyqrKT3mR1W3j2wWBQ8kXZjqOh99RaLK4l2fv2ZUQfuzxVfgV'
            b'w0bX/KfxK8diqDOOzLkn7bURla112TUF8CaNRhp60XMPBF/eAnkFgfOAQWdn7oB85a94WJZJRtJrWXPV9nvHd034CqLhMNiH'
            b'/Tf7n1mpgGexAlH7xaybocNmSBME2vtsiztCdhjEQqfR4Z8wAODoo0s9B8Db1f2nNYWRz++hemLRmdt8lj3+8tyWfy0eburY'
            b'7fmAiaZBoL3PuZk7H4SexnL2IxLkUDKsO01UTjyqEVtd84Qlp/ZMWjvCzOndLEsWnTlqoOvRaV/fWnDUWEMf1Y60C5H8nEq9'
            b'hnrZHG7quNpLQV3JTqb+KQESaXuZNEaw8xTFRPLBeW9JeOvfh8dZe2JpW2usob9uZMi6kSESIKkXNDV2tDJpDF2Olqwtby9m'
            b'3YTfdp95Er1+VAhquy4WnbnILWCRW4BQLGpob+GL2jRYHB01Lexv0Gjr7LgMTZmUB0SCrIwOS1gSDq+82zh6wb3if1IrSL/9'
            b'yK8vSyhJg7ToWuweaNQ/Hv+/9/td0Vr73Z1fZDqeAih6XJ6trvlAbSNZz/46QeP3aI/9q/n1FzJjsdtk0ZlGGnq2uuYD1PVk'
            b'en9MeFqkrK9pkYnSpsqdaO2A6FTasYBvyO4O/YqTqdcge4019JdIv0fqS3RPcAhPi/zjGUojE0JAJMiqmN21aJNXAEBYfDhR'
            b'BbLSaGhv2Zd0llQXAIBjj68kl3e/B+0Glsk6IdzISyxv7nel2D3pJcNnZfSuJOKqMaSx/e6vqL1xXlHFr9t0i9z+oRti9yqg'
            b'PSMiQb66vht1nr3ILWCiDXpXSTnpkiDw1KB+Qi8DoEMsnHtlC5YlSNzsfXBGpvKL85k34KvX8nAw+fy153dJMt6NgvqyXfHh'
            b'qLIDUzbqk1+iFfEkqmf6SX+j9xzP5g7+tHOrr5OwKiJGurbcPrjj/glZD/zPzf3wuj58RKRHfX+HlPRjaRxKufjoRTZco8fl'
            b'HfLfTPYLROoEjdG5ZC18KQtSk5zbOzvmX922Ne4wgT8SJU0VgedWH3t8BcexXRJk+V8/7UmMIGqlvBMRf3/nl7U3foYsCJIB'
            b'IkFWxexC/VTHWXvOcyF9LRJ7p9e+CizLH5EgR1Iu+ZwKvSN3qlZbZ8e+pLOjji98KCXtBwsSIAmLPzXt7Kqc2mI548mszp8c'
            b'seJDVcHm15ftSYxAle0Yv5LsBP2UF1mZxLWfUEbQy1xy60pmXtgQdH5dXNEjHO3k6wSNex+ccTsy+8d7xwnJs00uz/I+sWhl'
            b'dJhM74h/Q2Z1/rLI7WNPLU2vzJE/GNwcTD7/pDIXruEw2McDt2J8ZQluwqHroX0eis4Ob+xqS56J/yDvMZbDPE0dIc1UEAmS'
            b'V1f6sDzzRl5iQmm6qAulrgU37sYOfnYjx1h6DDG0hpwoQrEou6bgfnFqdG5CRhXKaQdBj8sbYmAFEdQJmrCn0xlp6NnpofTk'
            b'AwBkVOb1zC+y0DYeyDMiJAw2neVp5ohR/C5JpRn4itcstI1tdGFXtuLGCkhiS69QKVTUXmOlTZU9Xzwj2wB415+Jpr61jpk+'
            b'l8dhsLVY6sKuzg6xsEbQ+LK5uqjxJdkr991g0ZlWPBNzLSMDdR0mjaHOVOOL2oViUTW/vryluqjhBXmDUIVSg3MAqFDRN1CV'
            b'uqvo16gGgIp+zf8BiipJwYjhW1YAAAAASUVORK5CYII='
        ),
        (
            b'iVBORw0KGgoAAAANSUhEUgAAACkAAAAUCAIAAACf5oPSAAAB6UlEQVR4nMWWsWsUQRTGv+/NXG7PJBdEUBSt0ohioTaCELEx'
            b'pX+A2ISAWIhoYSOksIuNlYIQgm1KIU0KEewsVBAioqQQRElQxBCSXDLznsXGM5fbveyaFb9qmDdvf2/fznw7NDMAQaMXN/Hs'
            b'0cOXM15c0IhOpZN3L4zfPn91I272udrn5cWRqbEX49NHm4fUVCgoKZ8XINgeG6zsc/fELsgLGoNGNRWWri+DHVVPHz4+OXpT'
            b'zQiSuDE7+eHbp+6VBA80hrw4wJUFZ7MNtr/RPHvkRHtmoG9fdxsIbmq49/xxMxlUjSRRUtk9DxqjadQoFJLRdm49ACSDxunX'
            b'T8sid2GTcBQIhCS4fd/tzBdH0GDdR6NHSi92cQWNKfvkweGhZMDM8pqfhlZaq28XP1bDBiBkNLs/euvcsVO7Lp5fWhiZGkvL'
            b'rYCdaj201DSauhyTSUProfWn6KrYf6HK3jvxdaH0cNY0lPh6lWw1A3Bn7kHBvYbfprlXdvuMzS8tFE/ZGuTUiNRbjEKyh7cX'
            b'P9bdKdlsL85RnNv6eI4Zdm1mXtyVM5er9FSCP9aWX3151/6XrGyspo3tYMNq4icuXhus95el5rKdyJuv7y89ud6xLutCYbDv'
            b'az8bteT/3B28OC9OjVWy/9FdZbt+AZOk16Yns+FSAAAAAElFTkSuQmCC'
        ),
    ),
    'room': (
        (
            b'iVBORw0KGgoAAAANSUhEUgAAAQAAAAA0CAIAAADqjHE+AAAOT0lEQVR4nO2deVxU1R7Az8y9s7MMDCM7yK7IooKAu2aKuVUu'
            b'aVbPogJ7mmXv+axnvV6p9Vo+ppaZGpkV+cznhksGKi6AygCy7yAgy8AgDAwDM8z2/tBcYOace2dTZub7572/e35n7pzfvef8'
            b'zu/3uxTm+4eADRvWCvVRd8CGjUcJbsjFTBxzYNI4NIxJw2QKlVylbuuVqdQaY3XOhg1TQ84AmDgW58Ob7jci1ocXyLP3cmBT'
            b'KA8JKNWa5p6+EmH3jZau9BphblOnWmM59uDIpPk72+lxoVKt6ZYNdMsU3TKF0XtlwxAoBNcAQS72iRMCVo4d6cymE2+9vVd2'
            b'sLAhObeuukOiR+d+Wzk5zI0LEXguJbOkrZt4gzP9XXc9Ew0RyKhtW3MiV9fZRaGeh56fTFzdUJRqTVl7942WroKWroy6tkqR'
            b'PrcFALBmYtCaicFkr8qqF71+NIegcLgb99BK2I+dtDtd3D8w6OB0vxF7F8eQ7ZgevHM6/3RFi+HtoN8A3o7sD2aFrYz0xagU'
            b'pPAgRtgx35ocsnZi8OHixo/Ol9R3SUld7uHA8nPiQAToOEaqQTYdgzdYZsck1SBZcColwo0b4cZdNd4PACBouv1zfv1vxY1k'
            b'3wxcJh3+Q7Tiy2VvzSgl+C/QMSpcBUbRMh7YdMyHyybbMT2woxs0e78HbBFMoYDVsYF5b859adxIPUb/PTAqZUWkb96bc9dP'
            b'CaFqu2tWywQv3s5FUeXvzF8zMcgMd4ZKoSRE+5tay/BCpwHY0fH/rpj81YLx9gzjmBqbhn0SH3nkxSmOTJpRGrQYnFj0L+eN'
            b'O5swg89hmFpXQrQ/k+Rr07LRbgA8NuP8608sCvU0ur65we5pCTPN8E8PO6aO5GckzvJyNO38gcdmLA7zMqmK4YUWA+Cy6Gde'
            b'nh4BXX0aQoQ79+SqacZ6sVgSAc52x1+aaqzZrS5WxwaatP3hxWADwKiUn56Li3DnmlRrpLtT8pJY23JgKGNcHf/z1FiTqpjg'
            b'xRvv6WxSFcOIwQbw3ozQ2YFuZlC8cLTna9EBZlA07EiI8jf1Aygpxnbn7/KQAYS5Ov5j2miz6d4SH+FqYrfjcIRCAesnhxjS'
            b'gnRAebtPDhFYFu7jxCKxn2PBPDTd3LZgPA0jFB2kVGsy60Vnq1pL27rbemW9cgWHjvM5zGgv59lBblN8+USmNw4M2oZpo/9+'
            b'5oZ+XX8MSS1rXn4wa+hxnEpx4TDifFwSYwJm+rsi23k61MuOntc7oNSvG+nVws0XSnPXxuv6F1g0bFWU3/bMSv3ah9DWK/+9'
            b'shUu4+9sF8K3hwjUdvZWobYIW3r6SXdOG/cNYKa/69SRfCLXpJY1//OPwtrO3iFnujPq2r64XB7kYv9pfOT8UR7Ipl6O8tua'
            b'Udo1ZEPRwlCqNUKJ7Hhp0/HSplej/XcsjILvq7Bo2CRfl7Rqod4ay9q7sxtFk311/qGJMYE7s6qMHqiS39y5+JcrcJkN00Z/'
            b'PDscInC05Na/0ouN2i+d3H/er5uM3lpXazTrT+UvP5ilbfTfp7pDsjQlc11qHjIwjkPHl0f4EOyrZZCcW7f5QglSLMrgdep3'
            b'12sgZ/2cOLODzLHYe8y5awCeDiwia991qXnw2/og+wS1kLiaeywO8ybYoMWwI6sK+QbXL+ruQU6UNcO1JMXY/KF/GsAzY7yQ'
            b'wQ4nypqSc+tItX4g/+ZvRY1wmVhvnrXtTcqUqjOViEAuUkGHWlGo1D/m3YQIzA12D+QZambDnbsGEB/sDpeTKVVvnczXQ8HH'
            b'50vgEyE6Rh3r4aRHy8OaClEPXIBNM8J22D5BjUKl1nWWQgEJVu+JpgIAMCploo8LXO5Iya22XpkeCmo7e6/fug2XCXaB+QQs'
            b'Eqm+Hh5SCCWyU9CY4Vei/Ng063r9DgIHAIS4OCC33w9AX6ZwvrhcPgXqX2oUkwuTtgD4HMQGiERunNSZPddrnh2jM/iHy6Iv'
            b'CfP++Ua9UXQNR3AAANwpCwBQqNS5zZ166zhb1Xq2CuEbtjZivXlwAbGRcscu3Wwvbese4+qoS2DNxCBrNgAqAMCHi0itKBaK'
            b'+xUqs/THKvDhspEuSP1y6LTyvaAWcjbS3Snay3pDg6gAAB7K4UA2k8sGBDpGTV4SS0ftuBcJxcbSmFJQ3wOdUFmzP5QKAGCh'
            b'HA7dRpqP2gjh2/+RMAO+IgIA9A4or9xsN5ZSiVz5a0EDRGBpuLfVZmjgAAActQMgkZnDZWEBjHTivKot55BFw/gcZqwPb+pI'
            b'PpHUx9Sy5j6jzjn3XK9JignUpZmJYy+N99t2pcKIGocLOAAAGbDAolu1p4w4Ee7cb56GVZ0ggkqt+fJKuVH6c48KUU9mgwgS'
            b'65UUE7gjq9IKazpRAQAyJeJhw7Vl8ZqRXVery9sR22R6sPtaNeSsD5cdH4TYDLVIqAAAkRQWOw4AcLNnmaUzNkB2Q8f76UWm'
            b'aPlkeXMzPDTIKlMlqYCAk2esu5MhZVFsECSvuXNpSiYkeMEQlGrNfmgo1+xAtyDr25LHAQAFLV1wIXsGHjrCsdgAx9wYV0e4'
            b'46+8vWfoTEyuRAwFDsltfHsGYi73CLc79ufVbThTYNIQieTc2o3TR+vKeaJQwGvRARvPFpiuA48hOACgQSxtEEt9odthyyN8'
            b'9DYADh3PXP0kPOTTbeuxoQYgVSBGgwtJ550LasejD6XRFBQJxR+kFRmS/kIQoUSWWt68RHf8+aoov4/OFxvXAfWYc/dhcKkO'
            b'4XV+JcqfpW/U1PxRHvDR39zTr7U2oFCCCL8bRzKMdJwHYsuzFaXR6EjkygU/XjLD6L8DPJ3DkUlbFm5d+Ul/GgBq28WZTX93'
            b'eqgeCjAqBZlon90g0nq8AbU4eSrEg3htFSaOzQpE5OM2dfcRbc5I2DPwXQZ7TomTWS+Cv8n/Ghdkrr48FtzdAz5d0dKvUMGf'
            b'8X+bOiqtWpilY7DqYvPsCEgk1h3O1bRpPV7cJoZfGObqGB/kTjDS7oWxvsgiFIascwAAv1e2Jhy5PujgwRWTZviPgFy1cLTn'
            b'X8b7/ZSvf7wtKfbl1O5cFKXrbIQ7N8abl4OKYLcY7hpAt0xxrLRp5VhfiChGpRx5ccqylMwr9YRsgEIBm2aOeRtV4UOmVJ0o'
            b'a9J6KrcJHYK66+nouG/TkJ7cAGe7rfGRcJkBldrACByFSj20YvjqYwLB2nh4Jbxt88dlN4hqbsMyrY3FwcKGzXMiIBVak2IC'
            b'h50BYFRK4gREck9Bq/hqY8egg/f/le1Zlc9H+sJnFI5MWuqqaVsulH57rRruMAl2sf9i3rg5BNKuj5Y06SoO3tLTXyQUw4s0'
            b'ejiw0l99YtmvmZDwyXEeTodfQBflzawXmcIL1CCWfphetG3BeIgMh47vWxzzZHKGGfZieweUKQX1kKnO0nDv9/4oNHU3jAuN'
            b'SoXfYQDA19lVQw3gvkesWCg+WnoLqYmJY1vmRBS/Pe/DWWFxPi6D9ge8HNlLwrz/98KUvDfnEhn9ao1mexasOs3xUu0vhwcJ'
            b'4dvnrJmzY2HUJF+XB52tTByb7jcieUns5aQnPR3Qe3kny5uRMvqxJ6cW+dqM83HZYK6qZHtzaiD1UOgY9c7nC6yBh97LG38v'
            b'mBPkTqRsracD690Zoe/OCNVoQEefvLNvgIFTeWwG2ZK3KQUN8Gn3/ry692aEIst1MXEsMSYgMSZAplR19g1I5EoHJs5jM5BR'
            b'x/eQDigPFsJCJg1BrdEkHs0RrI2HZ95tmjnmfE2boMnk049KkeTizTZIia6k2EB3Ao8MC+Ch8dHc07+J5LuPQgF8DiOEbz/S'
            b'iUN29Iuk8vfTENv+Qonsl4J64m0ycczDgRXCt3e3ZxEf/QCA7wW1Jv2AV32X9OPziHJAOJWyf1msqatD32HPdViWjKcD6w3r'
            b'iIwYPET2CWoPFyMKmRgFtUaz+pignUCi/ebzpRK5afenOvsGPrtk5ADMoey6Wp3dMHgOOggii3WjcKqiuVFsbp/vY4iWZ2TS'
            b'MUEmMT+PIXyQXoysjXOHVkn/307rU5GFOOtO5pmhPKNao3njuAC5zk6MCZgXgq4qaSAqtWZ/HrkqTxaJFgPoV6iWpmQScUHq'
            b'zWeXykmlX/x8o34fNLHVEL7KrDxSgl79G4WqDsmWjFKk2HfPThhh+rrZyYJaZCS8xaN9ltwtU8T/kGEKr4hSrdlw5sa/z5Eu'
            b'fbr+VD48r08/knPrNqWZ1eW3PbPy2hBn3CD4HMbeZyeY+gMiIqk8tcxUjq/hgs5lYp9CteJg9sazBUZ8SNzsks794eI3V2GZ'
            b'GbpQqTWvHb3+SUaZsTzlCpV6U1rR2hO5Zv6St1qjWX1cgLyr8cHur0SZ/IuOxCu9WiowP4lao9mZVTVpd3p6jaGhWtIB5eeX'
            b'yqO/Pks2kuJBNBqw+ULJnB8yytpJfBxbK4WtXTP3XXhUWbCVIsmnF8uQYp8/NdbUAfpXGzsKWxHB8JYN2lFY3t6z6MDlOxGL'
            b'epSTF0nln10qD/3qzIfnjBNnm93QEbMrLemYgNQ34u9R2Nr18uFrk3afyzOg1JfhbLtSkY/qAIeOH1gWR/CTJXqzN8dUi6th'
            b'AYX5/iHi0gHOdotCPWcFuk30cYHUlFRrNBWinqyGjlPlzRfr2gdMk+IEAJjgxVs42mNWgGu4GxcyUGRKVbFQfKG2/URZ0w1U'
            b'9g8EPocRDo3LEEnlxMPpPBxYo/gOSLH8lq6h8UV+Thw/3fXTSXWDRcOQlWG1cqVepF/ymp8TJxj6w+s6e8nWBaNSKMhaY/Vd'
            b'vZVDPjxDzgAe1OflyAri2fPtmBwa5siiDyhV/QpVu1TeKO6r65SY2nM/CCaOBfDsfLkcVzsmA6dy6Lh0QClTqoQSWaO4r+a2'
            b'xHRGaGNYo6cB2LBhGZh2fmnDxmOOzQBsWDX/B4MMVmg81icpAAAAAElFTkSuQmCC'
        ),
        (
            b'iVBORw0KGgoAAAANSUhEUgAAACkAAAAUCAIAAACf5oPSAAAB1UlEQVR4nMWWP2/UQBDF35vdM5cT4lBCgQSIgooiSICSgiI0'
            b'CJp8Dmgo6KBBQuIDABIU8CVoKCASJQ0nkEKaUFABIhJKCH+UwLG7j8LkyHG2OQcjXmXtzPg3O94ZLyUBCEneeOXh4q0nL70x'
            b'JGFY+eK1M9OXTx/tx5Q5e/1xY+b2o97Fc4e6nSQZiZryZYbtr9LvmTSjUvaYvJAUkpJktbddxI7SyQOTN+aPJ4EAiQv3e8vv'
            b'P416kpzqZN4I1CcXsiVMTmQzB6cGK7uz1mgZCISYri686LazKO0AXlzzkBSTomQkgVj0AUiGpHtPX9WHVrJJOCMSjCSrCuqN'
            b'JCWNtkZFSBV7fIUkUhKm9+/ttlsSynotN33+FhbffWiGDcDIKN2cP3Hq8L4/Oi+trM/eWSAhNcHOtRlikmKSK+m23PQ1xF9J'
            b'N8XegRrb94R3RporPZe5qe1dk+wkAbj04PmYZw1bQ/Nv2YMeW1pZHz/k50NZjvlsEUChonNDEqrsZSHlbG90Rrc1VFxRHSV5'
            b'4/nZI03OVBJrm/3em9XBv+RL/3vekUNswDu7fvbYnl2t+twStiOfvV2bu/t4yM8YRqa6pNWNfqfl/8/dwRu9MQlNsv/RXWW7'
            b'fgA17tYyNZL3ygAAAABJRU5ErkJggg=='
        ),
    ),
    'print': (
        (
            b'iVBORw0KGgoAAAANSUhEUgAAAQAAAAA0CAIAAADqjHE+AAAOVUlEQVR4nO2deVwT1xbH78xkshIChEBCWCICKgLKU7GutaJo'
            b'be1zfaXPWrVqtdr1uX5aX6vVal1fa2tt3fjYutenT9GqiD714wJaFQSFyr6HsAbIQtb3hz4XSO5MJplIIN+Pf8385pxjMpfM'
            b'vfecM8jVKXzgxk1XBX3RAbhx8yJh2HMxirMxrifG5qI426TXmvQ6fWO12WR0VHBu3NCNbQMAxdn8HgMFUcP4EXEcSRhLKAUI'
            b'8qzAbDTo6itVJfdbCjMaM1Ob824Ds8mhAb9IGDwB278bhQvNRoNBrTSqmwwqpcOjcmMPCMk5AEcSJh4zx294IoPvQ966XqlQ'
            b'XDlcfT5JU5VPIbieSw7wQqIggpwNb6lL75M36BU9ovu8rRCBMutS/s8fWTsrjBvfc8l+8u7aYzYa1GU5LYUZqqLMxqxLmoqH'
            b'1OxIxs0PGLfA1quacq7nbZtPUswLieq55ABEkLlsuEHV2OagIGp4+ILttgZGgcI9i+v/OGO/HeJfAJZvYPCbn4uGJyIoZqt1'
            b'XOAnHf9hwGsLaq/9u/TQaq2ixKbLWT4BbH8ZRIDiTJsMoiwO3KC6zN8mg7aCYAyeLJoniwZgOgCgOe8PxaX9NVd/M6qbbLLD'
            b'4HnD/yMWYfsFl/22juS3gOBMuAuL9wPK5LBEQbYGRgGM7eEQO9BJMIJIxr4Xu+Wm34hpFO7+p2ZQTDTsb7Fbbkrf+Bgg7mn3'
            b'U/jh/bvP/Vf/bVmScfOd8ckgqP+ombR7cSmsfugYm9dz8b7Q2ZswjoOGGosjm746cvkRBk/gEIOdBoaHd+isDVErT+ECEd2+'
            b'/EfNRHE23V5cCMsDAOcLo1enCOPGO9yf918SolaedsI37XIIIofGrDnPEgbS6gXnC30HTaDVhWthYQAweF69vzjBk0XT5JIn'
            b'i+n9+TFH/bB0Jtji0MjPjmJsHq1exGPfo9W+a9F2ACAo1uOTJJ4shlavvG59Ij7c2WYJ1Q0AgBscKZuxllYX/PD+Ht1jaXXh'
            b'QrQdAEFTlnr1jXeCY58Br4lHv+sERy6HOH4m3X+AJGPm0mrfhXhuAHCDewdOWuw037K3v2J60bvs6JIgiPQNq3sRZDC2qvXN'
            b'dRCB75DJDA9ve1x0Gp7bBwidvRHBcDKXmY2GppxrDXdSVKX39Y0Ko7YFZfGYApFHWD+vvvGCXkPIPN5gHH7gxEWFSUspxt7x'
            b'qLuZnLtxWvvjCMbAPX35PQaKE2Z7RY8gtCMcOB5j84xaFbUwGu+eLz2yNnZzmrVvAWVy/EdOrzgJ2xOkhl6paLhzDq5h+3fj'
            b'SCMgAq28UFOZBzeiq6+yOThLPB0AXtEjBJFDyVxTdzO5+Nd/auWFbY6rAWjMulR+fDNHEiZ752uf/q8SmvKLf6f0t3WGlgab'
            b'gnY5zEaDrkFel3aiLu2EeNSs0Llb4PsqKJPj2XNQQ0YqZY/qspym3BuevQZbE4gT5lQk/+DwRJWWgrsP1k2FawInLgr5+5cQ'
            b'Qe2N4yUHVjk0Lqs8fQQKeP0DYrnZVLh7ce7Gae3v/mfRVOXnrH+zYOenhIlxGIsrGkrweXUy5KlJpYeJp7keYf3sdFR1difk'
            b'LNtf5u2UyV4H5/EAYAqlZOa+BTs+rTq7g6RpecruAut5NU8Qdr1l6crk73X1lXANtay7Z6lLPwn3InGvhz4ZAMKB4wmTHerS'
            b'T8pTk2yyXn3x15qrR+Eaz4i4rrY3adJr62+fhWtsSjq0iNmor774C0TgHZvAkXS304ur83gA+MSOgetMem3hrkUUHJQeXgN/'
            b'EEIYTF5oHwqWXRp1eS5cgLE49nuRp+wxG/VWTyOIOzUIBQAgKMbv+RJcV3v9uK6xmoIDrbyw+eFNuIYTEE7Bsktj0qqd4EXX'
            b'IK+/dRoi8I+fgTpipLkuDAAARxpBuP2uuPgrZR/lxzd79hoCEbTWlFE27qIQZkMZNS0OcVR1bpfwpQnWzjJ4Xr6DJiku2VXk'
            b'4NI8GgA94CKzUd+cf5uyj4Y7KQ13Uihf3inhR8TBBe1rTaihzL6iLn3ADY60JggYN78rDwAUAMAmqmBQFWebdBqnxNMlYImC'
            b'CJcgNZVUaugsIj+/B3KW162P/UuurgsKSCw4aBXFzoila4AwmBEf7EAYBLVsquJ7jvKouHzAqGmGCLpyahAKAEBZXLjI1oI9'
            b'N9bgSCOiV572jITNiAAARq1K+eCqo5waNS2KywchAt8hk7pshQYDWCnufBb43w83T2D7hYhHzWp/HGWycYGIHxEn6D2UTOlj'
            b'3c1kU6sjnzmrzu6UjJlrNTUIZ/uNmFZx4lsHenQVGAAAYCJICEGZXXqljDw8WUz3ed/ZacRsMlYc3+KQeJ6gqfhTmXMNkusl'
            b'GTO3Mvn7LtjTCQUAGIkmuO4qXmdS9ft2wm0yKmbPwHJYWKIg79jRDnfa8UEBAIamWrgI9xY7JRg3oCn3RvE+WKYkZepvndLV'
            b'VUAEXbNUEgUAEDaK8ejW1562KG5I0pJ/J2d9Iix5wQ7MRoP8AjQ1qE88RxJGh+uODAMA0FKYARdhHA9uUC9VSTZlN9zgSBS6'
            b'8KcuyzXptW0OmgytBIGxbKsfxzgEbfBMOmdkKFik+sLeoqRlxlYaA6hOTQqavNhqzROCiBPeLdr7GX0BdEAYAIDWmtLWmlKW'
            b'KBii8x06lfIAwFjcPt9cgqd8ps0IBO0HAFHCDMPT16ZIcL4QLnDs2gtJVMVZJfu/tKf8hSS6BnlderLv4EnWBH6vTC85tPqF'
            b'fAgvisdLcsrsK3CdOH4G5bUgnwHj4He/rq7C4laDrlEOt+xhYxopj6gbgq7BMYV25DFqWu6vmeCEu/8RVedgVTIMnkA0ZIpz'
            b'IukgkB0ADL5P0OQlFBwgKBY4kaDQvin3hsXjWkUp/EKffmPJ91ZBcbZXzCtwTWstbJpIBxjHo/t79q6ckqfpwTX4L7nk1XlO'
            b'C6Yj8HgA1N8+Q5jtI53wKaTG1Boh01ZCMrEe0ZB50eJxNdFDFze4N/nFO7+X3yJsQmHPPAcA0HDnXPrM4Db/lNmX4VcJ4173'
            b'e+Vte/zahDxlN+QsTxbDjxjgtGBeOI+L4g0qZW3aCb/hiRApgmKRy4/krE8ku0uPIMFTl0vHE1RFmvTa+pvJFk+RSUENm7c1'
            b'Y+kwvbIGLmOLQ2XTV8M1ZoNOVZxF6BGCyaBrn8WZ9+PC2M1p8E54obM3Nefe0FQV2OOdJDVXDsmmrcK4ntYE4jFzmx/eckIk'
            b'DgRBMXHCbLhGVXyvKTetzcGnXSEqT271G/Ym/IkC43pGrjhWdmRd5e8/wX8xOAHh3Wat9+47iihyUHvjP9ZeG6Grr1QVZ8Gb'
            b'NDJ9AqJXnclZnwh5BYFHaN9eSw9CvvJHKB9coyPptbWmtOTAytDZmyAajMUNX/hT1hdjnbAXa9SqFJcPQh51RIMnFf+ygu4w'
            b'HAuC4fBPGABQeWpb+wHwNC9FVZJde+M4oScUZ4dMW9Vv653gxBX8HgPb7A+whIG+gyf1WnY4dks6mbsfmE2V0O40deknCW1w'
            b'pBF9N1/vPneLZ89Bz2ZZojhbEDU8/MMdMWsvMoVSQjvw4il7qDq3i/Bnk99jYOBEKkWnlOLZCcxma2cRBtN/5HTnRPLCea4x'
            b'VtEvn3vHJpBpW8sUSoMmLw2avBSYzfqmWkNLA4KzcL7Q1pa3issH4Y/d1Rf2Bk1ZStiuC8XZ4oQ54oQ5Jr3W0Fxv1LRgXD7O'
            b'FxJmHT/B2KpWXDlENm5bMZvyt73fd3MavPIuaOryxnsXm/P+oCuM/6OpeNiYfRnSoksyZg7TR0J3GB2B5zITdXUVxfv+aZsB'
            b'BMEFIo40gu0XYuvdr1fWEG776xrkikuwF/W0AcXZTJ8AjjSC6S0hf/cDAOQpu2nN+tYqSkoPr4FrEIwR8dEuurtDP0J+bhfk'
            b'LFMo7SJNU9qm5spTdtdeI2hk4hjMpvztC/VKBaGw9PBaRxXIWsPQXF9+jOAJ0n4qT2+3tuD7BDKTdYdQf+t0FyzFbo+F3PS8'
            b'Hxc2PbhGt+Pi/SsJe+M8QtdQVbiHyhYEeQp2/cMZ7RnNpvztHxDOs8UJc3z6jaU/FmP1hb10e+n4WBgAJp0mZ0Niix1V8ISU'
            b'H9toU/mF4tJ++Oq1PVSc/K72+jGajLdBU5lXemQdoSzs/W24wI/uYOSpSe3zr7oalquTDCpl1spxdTdPOdyf2WgoSlpWctDm'
            b'X/nC3YvpmKTKU5OK933hcLMQKk5ubf4zHa7BBaLwhdvpfoGIXllTl+74r9i1sFqeZ2rV5G56u2jvZw78I6GtLs5e9Xrl71Te'
            b'I2s2GfN+mFd29BtHrZSbjfrifV8U/PwxZEGQFsymvO0LCT9V79jR/vEz6I5Ffo5sp9fOCrQ+1WyqPPVD5tLhjRkX7HRjbFWX'
            b'H9t0d9HAppzr1K2YzaWH12Z/OU5dlmNnPKqizHsrRr+oKlhNxcOyoxsIZd1mfkN3gn5TbpqqKJNWFx0c4gJtdXnu/a8n3l/9'
            b'14aMVArt5PXKmvJjG28vjCk5+JVD8mybcm9kLB6c9+MCm94R/wRVUebD72ZnLHu5Jf+O/cFQpuLEty0Fd+EajMWN+GQPyVeW'
            b'UKaKtsmVS4BcnUJQI/IsbHGoMG68V5+Rnj1egvWUNJvU5X825Vyvv3W6MfuK2aBzQKSW4If39xnwmlfMSJ4sCnKjmPRaVXG2'
            b'Muu/denJhNU/EHCBiBcSBRHolTXk0+mYPgHcQIKefACAloK77fOL2P4ySP90m8JAmRxPos6wFlHev0qteI3tL4N3g9XKiyCJ'
            b'LZZBUMJeY1pFiabiYdvrbBoAz/pj+Uo5kjBcIMJYPIwnMOtbTTqtTqlorS3XygvoXrlvA4qz2ZJQtigY9/JHcdaj9wuZdFpd'
            b'o7y1pkxTVUDfIHTj0lAdAG7cdAqI5wBu3HRi3APATZfmfzYhQmYuh/mjAAAAAElFTkSuQmCC'
        ),
        (
            b'iVBORw0KGgoAAAANSUhEUgAAACkAAAAUCAIAAACf5oPSAAABxUlEQVR4nMWWv2pUURDGv+/MySbLbhLEFBaBSFCwsBCxiZ15'
            b'BDvBSlLZGhtFxD5WglUq8Q3sfAEbkShpxGASSMDCIOiuiZs757O4uibsvclec8WpDvPn/M7cO3POUBIAeUaLG8/ub794Qovy'
            b'DIclV87ceDB9/a6yHmPjx+etlcW5S0uvRqemoQQGVJRYaiH/rKWq+56MPRxPnsmz2vJW8va5y7O3lqAEEOTa09vft98XhXNk'
            b'4jStPIGqbEixfWr8/JW+wprtgs9AyPc3nj+MrUkl58F/9PdsAO5KjuRgAKnkgy4E5f7p5XJV5HFsksEEkAEkynOiRYCABlvj'
            b'yJAj2EOLPAMJqTVz0VqTkEoPKoH03U53/W09bABkkHx24fHEhbljnbubqyuLV/Pj1sDOJfX2oKTkDFbokJtSb6+vqdyUNUpt'
            b'eYfGGBhopcnkptAYq5MtJQAfl+8MWWu/1idn93usu7laJQTlbCm/W0TlNVm20fBtPRhSwjZjMPyu2MLSFUSzM9cWar1Tyazz'
            b'5duH1/23xHc7BdkLtJGzNx9Zc7wqtZTNYJ21N+/uzR9SFg0UgPa/7oRG8//MDrRIi3Wz/82sclB+AunUxyVMf6pnAAAAAElF'
            b'TkSuQmCC'
        ),
    ),
    'timer': (
        (
            b'iVBORw0KGgoAAAANSUhEUgAAAQAAAAA0CAIAAADqjHE+AAAOnUlEQVR4nO2daVgTVxfHbzZCwp7IjuzKoiwC1aq4oFa0Sq2i'
            b'gAuuuLRvta1ttbYqj1Zxea3gvmGpKG6N+NYdFFBwA2QTREA2BUHCJkICgWTyftDHBZI7k0kmGpLfw6fMf845TO7NzJw55w4p'
            b'wsYNaNCgrpA/dgAaNHxMqHLtTKfT9XRpTAaVThcKBKLOzrb6BrEIUVRwGjQQjWwTgEqnW3p72AwdbOnlwbKz1jc3AyTS+wJE'
            b'KGp9UcctevKioLDi1p2avAIx0nvmg7a+nqFNXxw7Il1CQWuboLW141WrwqPSIA8kjPcALDsbr9DggVMnM4wMsVvnNTQWnL+U'
            b'e5LTVPEUR3CBh6NMnPtDBJwl39cXPcFu0Hb4kIlbwiGCyjvpV9dskLa1v//YwEOR2N31BBGKGp6U1uYX1hU8rryT3lhWgc+O'
            b'z4LZny2YLeteVZnZl35ai1Fs4tw/8HAURBATENLR8qrbhzZDB0/asVHWwHBwPXzLkxu35LeDfgbQtzAfsfJbt6kBJIrMNww6'
            b'fdhDFs8bvDC08OLV1D/3vqx6LtPueqYmhtZWEAFVS0smgzSGNtygTkmZTAZlhUylmLg4mbg4gaCpAICa3PyH//xbeOGKoLVN'
            b'JjvaBvrwf0QiBlYWt6MOYPwWKHQtuAuJ44HG0DawtJA1MBxo6egoxA50TJNI3nNDFl+Pd58+Bcfof2eGQh7w9aSwxPOfL51P'
            b'Imtuu99h4ek2YfPab9Ku+iyYrYQjQyKTPWcGEu1FtZB60LV0mIEHd47f+JuiphqNoe23ZuWMo3u09fUUYrDXwDA0+CJ89axT'
            b'0Uw2i2hfniHTqXQ60V5UCMkTgMEyDOUc6+8/VuH+HPxGzDp9VAnftMphPcRn7rlYfXMzQr0wWIbOk8YT6kK1kDABtA30Z544'
            b'bOLiRJBLU1fnkNiDijqx9CaMbK2D/t6vpcMk1Iv33BBC7asW3ScAiUKesme7qaszoV5NBzh/FRXRLYWqAQBg7OQ49vefCXVh'
            b'4elm7j6AUBcqRPcJ4Lt8qf3IYUpw3O8Lv0GzZijBkcrhOTOQ6B8gr9BgQu2rEB9MAGPnfsO+W6w0335rftAx7qM0dyoDiTRk'
            b'yTx5DHTx29ubXkIErgETGYYG8rjoNXzwHGD8hjVkKqZnw4hQVJWRVZaSxi16wqtv6OTzaUyGDptl7uFmP2qY9WBvLJc3dF3d'
            b'Yd8uur5hG87YPz1KEpLOLf2x5+dkKoXJYll6e3jNCbYdPgTVjtOEcVo6f3Ty+PjCKL91JzVy3+KEeGnfAlWb7h40Nf3w3/js'
            b'Q+A1NJYmp8I1RjZ92Q52EEFz5bPG8kq4kdYXXFljk8i74W47fIj1EB8s+5QkJCVviWyufNbt83oAKu+k39sfzbKzGfP7z/3G'
            b'jUI15RE87faug+0vW2QKWuVAhKI2bn3x1RvFV294zpo+4Y+18OcqVG26lc+g8lt3cHtsKCmryszpO9hLmsBrTlBGdKzCC1Vq'
            b'Hz76Z+F3cM3Qb8NGr1oBERRdSby5fbdC45LKu69hcNhcVLUYQRLXR5xb+mPP0f8+TRVPOWHLr/2+CbUwjsZkuH41EWOsvYPc'
            b'k5zUyH2oMnOPgXI6yoo9DdlqaG2lnJu9T5w3E0DP3NR+5HBU9bW1m+CH9X1y4s5C6mreooZp6YwjsahncCNcVXfvU3ztBtyL'
            b'lyYf+nYCOE0Yh1rsUHztRu5JjkzW886eL7xwFa6x9PJQt2eTQoGgNBmlkEv+m1REKMw7Ew8ROPqNYNlZy+lF1Xkz6B38RsB1'
            b'QoEgYV0EDgepO/fBL4QoNJrZQBccllWahiflcAGNwZDfS07cP4hQKHUzieQRMl1+LyoNGQBAopCtvD3huseXEnn1DTgcNFc+'
            b'e56dB9ew7G1xWFZpuvjtSvDSxq0vSUyBCDxDptEY2kqI5JOFCgBgO9ihPn5/ePY8bh9390dbD/aGCFqe1+A2rqKgVkN18ngK'
            b'cZR9/Izzl19I26ptoO8yyf8h51+F+FJFqACAPo72cBEiFNbk5eP2UZaSVpaShnv3Xomllwdc0N6j1wQfT+9l1BeXGjs5ShP4'
            b'LJitzhOADABA7WCoKywWdgiUEo9aYGBpYT8KJQXZVI6nh04iOXFnIVtNBzhbyJ1yVV3IAACGEUrCoUXGTi4NECg0WkDkZgqN'
            b'BpdxC4sU5TH/3EVBG6zjTJ3zoWQAAFUbJeEga8OeBmmwHexmnT7aF3pHBADo5PGfpT9QlNNOHq8g/hJE4DLZX207NKgAADKV'
            b'AhfBfz80vMWgr6XnLAmJRZo2nclmW3q5Ww/xwdL6WJKQ1NXeocDAsmJPe4cGSy0NotPdZ0y5fzBGgR5VBSoAQCwSwUVqninD'
            b'jqmr88SI9XIaEYuQewf+Ukg8b2ksLX+WkQWp9fIKDU4/ckwN13QiAwBQb3Dp+vpKCUYDAABkxpxoeKL4xSmyjp2CbDWwtHAY'
            b'jfIwtFdCBgDwm5rhIl0TTdW+kqjOzEnZGkWE5ZLE5NbaOohAPVslyQAA1IVizAa6yLMsigaM1OYVcBavgBUvyAEiFOVCS4Ps'
            b'Rw5j2dkQ4fpThgoAeFFQCBdp6egY93PkFpXgdmPs5EiBLmLVUFImFHS/EhN1dsHNylowo6WrCxcIO5RRoSCRvNPx1zduI7RE'
            b'IvckZ/h3i6X2PJFIg2bPSNq0g7gAPkGoAICW6pqW6hoDK9jjsAFTvsQ9AWhMxvwLp+AlnzvdhvWcAJ3tKKOByTaSKRImyxAu'
            b'UGzuBSPcx8UpW6PkaX/BSBu3vvhakstkf2kC96CpqX/u/SgH4WPx5sLm6b0MuM4jZBpVG2fRcr9xo+Gjv7W2TuKjhjZuPdyy'
            b'rGWkZgNd4YK2OhSPCqeTxzs1Z6kSRv9r4O0c2vp6rgHq1Z/0dgJkwnUMI8Phy5ficECikIf9B6XRvupBjsTPW6pRiuQcx4zC'
            b'vrYKlU63GzEUrnlV8wKjNUWhpaMzcYu8mVPsVGVkwc/k3vNnKi2YT4E3E6D0xk3UZOjQZQshPabSGL3qB0gl1msqUu9K/Jz7'
            b'GOWiy9i5n8NoX4yRDAwMQF2EQp77HABAaXJqpIdvt7+nd1HOrv3Hj3Gf8bU8fmUi+zi0NMjV2XKQu9KC+ei8uR/qeNVadCVx'
            b'4LQAiJREIc84upcTtgLrU3oSacT3yz5HW+FDKBCUJCRJ3FSLoQR14pbwvyYF8Rub4DIjW+sxa1bCNaKurjr5KnCQrq6eK4Zf'
            b'XrU+LOEcfCW88RvWVD/IbqqAdVorikf/u+T36w90Pan5AK/Q4Oc5D5UQiQIhUchec1AWO6p7VFTd41rjXUIg/fCxgVMnw68o'
            b'6Hq6wbEH0qIOPIiJg58x2Pa248JX249C7zMuupwo7bURrS+43MfF8EUa9cxM5pyN4YStgLyCwMzNdfrhXZCv/DVV6VlEFL22'
            b'VNfc3L57/IY1EA2NyZi0Y9OJoPlKeBbbyePnn7vgM3+WNIFLwITkiJ1Eh6FYKFQa/AgDADKOHu85Ad5l97lFJY8vJ6J6otLp'
            b'fqt/WJZyaeRP31l5e3Z7PqBvbuYy2X969J6wxPNYRr8YQdIPH4MIiq7eQDXCdrBbdI3jv2mt1WeD3q+ypNLpNkMHB+zcPO98'
            b'nJ65KaqdksRkVA0+so+fQT1tWnl7Dvs2jKAAesYDxGJpWyk0mnvQVOVE8tH5ICWctHmHg58vlmVr9cxNhy9fMnz5EiAW85ua'
            b'21+2ULS0mCxDWZe8zY+/CL/szjsd77tiKepyXVQ63WtOkNecIKFA0N7c0snj0XV1GSxD1Krjt3Tx2wvOw0om5UGMIJd/Xrfo'
            b'2jl4553v999UpN2rycXfe4SRxrKKyrsZkCW6vEOD9UyNiQ7jU+CD3+/W2rrkCBlfAUQiMdkstoOdYV9LWUc/v7HpJtpj/zZu'
            b'fT7nAnabVDpdz8yE7WCna2qMffQDALLjzhJa9f2y6nnaTpTlgMhUyldRW4heHfo12cfPQLbqmZt6z1OLdFD3AoecuLOFF68p'
            b'wbEYQS6vCuc1NKIqUyP3KapBVhrtzS/v7Ysm1AUAIDMmrjpTcsL3LUa21n5oN+sKoeR6shq2YvdEQoXP5V/WVWVkEe345vZd'
            b'pUmYXnLWVld/PXwrocEkrNushOUZxQhyZXU46n2215wgx7Hoq0rKG4wIyTsNKw1SEyRMAGGHgBO2oiavgDivd/cekan94iHn'
            b'X3hjqzzcP/T340sJBBnvRmN5ZVrUflTZpO0bdPqwiQ4m5ySnZ/mJuiG5xrPjVevJkIVEZEUQoejGxm23duyRdceE9REF8RcV'
            b'Hk/uSU7KVrnefCor6YePVWflwjVMNmvSjj+IfoEIv7GpJIGoxJeqILXIuau9I37ZyqRNOxT4I/HyWfXJWYsy/4rDsa9YhFz8'
            b'ae3tXQcVlSlHhMKUrZFXf9sISQgSgRhBrqwKRz2qDqN9PUOmER0M9pVeeyuwKn8xgmREx8ZMDimXUqqAnS5++9190dH+06oy'
            b'svFbEYvTIvefCFnQIPfbfOseFcUGzv1YXbCNZRV3dh9ClY1bt4roAv3qBzl1jxS2/IQqgt7m0vCk7MzcZadDl5bfuoNjOXl+'
            b'Y9PdvUcOjPzy1n93K6TOtjozJ3pi4OVf1sv0jvi31D0quvD9rzEBIbVE3uSgcv9QTO3DR3ANjcmYsnsbxleW4Cb7BCwf2ush'
            b'Rdi4YVcb2Vo7+Y+x9R1q5TMI0ikvRpDG0oqqzKySxJSndzNEXSh9Lbix8HTrP97P1neoqasTZKAIBQLu45LK2/eLE5Je5KN0'
            b'/0BgslkmLv0hAn5DE/ZyOj0zEzbamnwAgBf5hT3riwytrSCvcZcpjNcv48Aofp9n9x/ga14ztLZiQ1eDbX5aBSlskQiJTEZ9'
            b'3cHLqueNZRXdd5RpArzvT9/cjGVvw2SzaEyGtr6eqLOzq0PAq298VVPbXFlFdOa+G1Q63ci2r4GVpY4xm6qlRdNhdvH4QkFn'
            b'G7e+5XlNc8Uz4iahBpUG5wTQoKF3oGl116DWaCaABrXm/zlFSbUmg1CPAAAAAElFTkSuQmCC'
        ),
        (
            b'iVBORw0KGgoAAAANSUhEUgAAACkAAAAUCAIAAACf5oPSAAAB3UlEQVR4nL2WP2gUURDGv2/eO+9O40YshARrsVD8AzY2sdKU'
            b'FtHGMtgZsEhAEQWRgI1gLykCqcRW0EZsbURR4QhimWAIIQYuOXPvzVjscXrc3ubWrE61zLzZ33s7O98bmhkADVG8ezP/5N2z'
            b'RfFOQ0Svpc6J2ZmLt27GdttVKlsrqwuTU9OvXiTjY6ZKERQ0PzBC/n42K/re/bGH42mIGqKZUgvvL4OtUcfOnLr88K6pgiT5'
            b'cu7B+tdvGdlk/egR8Q5wRcHZbJjVR5Pxs6e7jgOHDmZ8BlJDePv4aTVJTGNPjf6eDWiMFlU1kkLSVPvXENQQ3y89L4rcgw2S'
            b'TgSgEGTOmcQ7gID1t0ZuSg57aNMQQcLs2MkT1eQwYMCgjRrA3Wbz+5dGOWwAFFq0K4/uHb9wbs/Fa43lhcmpdLslsFNrt1qm'
            b'miMyaSi0fnY9hcWoRCvt3JVajSI5ypqGfK1aJtvUALy+Pz/kvwZ0RHO/7G6PrTWWi6RgMNusoy0mJHO0ffi27k/JZotzdOJc'
            b'p3iZVTSYeHf+2vVSNZXc+bG18uFT9y7ZbW6j//Rm4v2lO7erIyNFqQPZ4mT14+fFqzd6nFkDBcx2NjYrtbqZkv99dhDvxDtT'
            b'ljq3/JtZ5U/7BRrjzZzLGCdSAAAAAElFTkSuQmCC'
        ),
    ),
    'hub': (
        (
            b'iVBORw0KGgoAAAANSUhEUgAAAQAAAAA0CAIAAADqjHE+AAAPaElEQVR4nO2daVhTVxrHz82+QFhCCPsWcaGI4gIK1oooVMda'
            b'R0drx7VV1Grr1Efbmdppbce2tnaG6ozUthatU1Gn1lbqUgEBRUA0CqKCgILshLCEEEIWkpv5UB+rkJx7k9wbCeT38d7/Oe/7'
            b'3JyTe5b3PRdx/3g6GEz0qjY9bRdsyoWKtU/bBZuSJw562i48AeVpO+DAwdOEZk1hJo3BY3K5dDaTxtDotBq9VtrTqTegRDnn'
            b'wAHZmNcBmDRGlF/4s4GRk32fCXH38+V5IgB5XKBD9c2KtnJpTamkMqfmWnFzBTqE+oMLix7i7mRBQR1qkKu1cnWfXN1HuFcO'
            b'rAHBOQcQufu/OuHFJWMT3dk8/LW3KWU/3Mk8XHK6urMBZ5HH5wA//Dk23MsVIl6Sln+nVY7fn7gQYcqCSRBBbnXrpvTrpu7O'
            b'D/P938ux+M0NRIcayqXykmbZzWZZbk1rZZvCsjmA99wNPnM3mluq+27hvZQNOMXcwPDRbx2FCEr/Ol2n7Op30SV8eujG/ZBS'
            b'ai0VpwNwsnbsunfhkvX1YL8B/HjCv01/ZcnYRCpi9oRBwHXbFP3ShqjFP5Vl78pLretqMau4D48d7MaFCBg0854mh0GFV1ju'
            b'xDKrQnOhUZAIL9cIL9dVE4IBAOLGDvdf17Tln9D3dptXD9eNJQwy1zrLM6DhxC61tA6PGKEz4CYQipGHT2GwmQJ/SCkmHts4'
            b'YHBhvyN+YG0aAciaiX8sWPfdyxFzLGj9j6AilMXhswuSvntjyssUK+oZekz244uSvpiUctt77gZggyeDUISzVpNuxa4w+dC5'
            b'DPbhRTt3J77pxOAQYolNZ30wc8PRJbtcWJYMo4cwNCe3kFd2h39whu4iINuWcNZqCp3ct5x9YbwD8Dku51bu+8OoZwm3N1s0'
            b'JX3ZXg+uG+E12zsuYdMiPspi8v1ItUJ35ntMXUCqCfvCSAdwZTmffDk53HMESSbHCkecWPo5US+WoQTLKyRs+49UFjGjW1N4'
            b'Pb+O1Prti/4dgIpQDix4f6yQrNb/GxHC0K/mv9tvCdUBAIATEBa06hNSTTiHTnISRZJqwo7o3wG2TVs1MyTKBobnjJy2esJ8'
            b'GxiyO7ziV3ODIkg14Z2YRGr9dsQTHSDMM2RL7HKb2d4Rt96T624zc3YDgvjO32xNBXpNb5+iAyLwiF1Ec3JMwwDotw/wacJf'
            b'6BRce8M6VH+lvjSruqhcWiNVdiq1Kg6D5cFxm+AzZmbI5JiAcXiGN85M7paY5e9k/dtC3wcfv5Q3vXSsYOB1GgXx4DKnBHis'
            b'ixLFhQgx6+FHv0BlcfVqpWVudJVk1f/wSeS/igBi/FegMNjCmSuafiH+yffJpbLiDIigo4vtFujPFwVDNLLa+o6aWrghhURq'
            b'gXsD+b25Tw+aGBswHk+Zs5WXd+TsfyBrGngrr/bGnsIjInf/f8RvfD40BrOq5eP/sDv/O5nKvG0gu0OHGiQK9amyxlNljWsm'
            b'hex9YSKVAvuDoDDYvNFTZTcvWGyxt+Fud8UV3hiTP4FXwtqm0/sA0YEqPdUl5bsWQwR54qCpG9fOeBv2iqs4l3lxt43+Fn8f'
            b'Am2MXoKpRg3o2xl7Vp78u9HW/4jqzoZlJ97Zdj4ZMzCOQ2ctDIvH6evQIPV6zc6cO5gypxETrTTUcv4A5C5LGOQ2fng9eaM8'
            b'7AA+zgI8c99t55NTb/yMs+pDxelbzn2OKXtxzAycFQ4Z9hZUNXer4BqWEDZIwEPH1V+0nc0QgbdjPfRRB5g3ejpmsMOZyrzD'
            b'JafNqj2t9NzJsmy4ZrLvM0waw6xq7R21Tn+uEtY0AQA0Z2uXBwz6vtac/0IEbpEJbG+RlVbsnYeNfrZoClyn0WnfOv+FBQZ2'
            b'5aXCB0IMKn2c10gLarZrKtowpj1UJtt6K5LMgwa96QBsBHGEBlEAAFSEEu03Fq47dTdXquy0wMADWZO4sQyuGeEOix8ckii1'
            b'OhtY0cokneKzEIEwfhWFiJ5mv9AAAKEegVwGxlNIKz1nsY09hUemBoyDCBq6Wy2u3E4RcDEi0vSqHkIMtWR8y5+ywNRdGtfV'
            b'Y+pC6cU0QmzZIzQAwEh+IFzUh+puNN+12EZWdVFWdZHFxYck0f58uGBgrollyO/k9daXcwLCTAl85m4Yzh2AAgDwd8HYmilr'
            b'rVbrNDbxZ1gQ4MqZHeoF16ia7xNlTpJ1EHKXGzzO+iVX+4UCAMDMcjQ3k8sBBAaVkroomkHFWHNT1t4iyqL00lG9SgERDOfQ'
            b'IAoAgI2VIdGtIWY86mCUwDnj1RnTgjASX/Rqpbw8nyijelWP9NIxiMAjdqENcnEGJzQAAM1YcufjKDS9NnHG7gly466ZFDLw'
            b'OptOFXBZ0QH8Z4MEFBPxOY/Tce00qsHYKTOLlvMHvBOTTIYG0VmeM5Y1pe8h0KK9QAMA6FGMgAU2nahU5iFOhLfrvhdhp07g'
            b'wYDqm35OJsSfR6iaKuV3C1zCppkSeCcmNZ/+jwHVE2t38EMBAKiwJriOLF5b0nJuf29jBfHV/voN5C5T4O8WOZtwo4MfCgCg'
            b'o7cLLhI6YazZOSCK7oortUd2kFFzp/iMtgMWwjg8UyUpAMcizzivkdYci+IAJz33i+9+thQWvGAFBr1Okg0NDRoXz/YmNxV2'
            b'EEIDANySVMFFTgzOaEFwmbTaYjNjBMEMKiziraL9gUan7XdRo8OYnHDp5h2M5cykwwWqvqc2CG7NPvzg0F/1ZK43tF445L9o'
            b'G0I18RAQxCvh1QeHt5PnwCCEBgCol0vq5ZIAF9jWzKJnZlncATh0VvYr38BDPoP/NXdgB1D2YQTMeHDNm517cDDCTnuxLJKB'
            b'svZ2XdoOa9JfcKKVSTqunvaIWWhK4Bm3ou74TmIXoAY5Dwc2+XUlcN2K8fNYNAvXguaMjIW3/mZFW7fGSPqfRKGG1xzpY15i'
            b'a6QPRoxxC5ZFwtGreso+WmCD1v8bLRmwLBka10UQ+yfbeDJIeNgBLtcWw3XubN62aSstMEBFKFtiVsA1RQ3Gdz3rZBhJsXNG'
            b'+eBYVX8Ii0aNH4ER9NEot/WOB5XtJFq312bmussLlHWwfDTvOett5sxg4GFOcMb9QrVOA/+P3zz1z9nVV6+YaKymeC9u3RgB'
            b'RnJTbo3Y6PXbrV3wguFCl8RQ7/NVuCI1lo0PFGKdfXtbgmERzq+VLa+evNrv4rGlMTNCPCGl+FHzPOOWS3OPWGMaP5LMVFGS'
            b'ydQOblCE88jJiirjv8jQ42EHkKt7fqm4tCQ8ASKlIpSjSz5dfmJ7Qf1NPFUjAHn72dWvT1kKl2l02rNVl43eut6InYGQ8uKk'
            b'KV9mtikxtjJE7k4fJ8JCsgEAWj16y7oO0KdHu1T9ZzIbfhaLX090ZsKO2whZ809FxRVVi+XLDPhpyzsetOxDKsdkAJhXYpLd'
            b'dQCESpmw/CW4prWsovF6/6H+77/KvqLji8Nnw48z4TG5J5Z+/tnlQ1+LT8LjQ0fwAz6Z/UY8jjzj9IqLcrXxWKPmbtUtSVcE'
            b'9BMBPjx21pqZi4/m32s3Ge8V6eN2Ytk0FxbGElB+bRsZq0B1XcodWbeS502AaKhMTuimr26//7wN9mL1aqX00jHIUEcQs7D2'
            b'v38n2w1iodLoCR++A9dcS/1+YAf4fXW/TFqdfvcipiUmjfF+3Hrxa2nbn1sT5Rfeb3/Al+e5YExc2uJdBUnf4Wn9qAHdV3Qc'
            b'IjhV1ohZySiB87VNCXtfmBgT6PF4lCWLRn0u2DN1UXTe+lm+POy8p9N3YftE1vD1terLtW1wjfOoaL8/biXJgX60ZBwABoOp'
            b'uwiNIZyJMW0bMjzxXn7vQsosUTSeY2t9nAVbY1dujV1pAIYOZZdMrWBQ6XyOi7lH3v7vdgZ8dfXQjZp3ZoTRsYKHWTTquijR'
            b'uiiRWqfv7NUqNDoei8bnMDGjjh+h1OqOleL6coQFoAbDup+uiV9PdGLABkL+i//WdStHcc/kJ2qIQtVU1XXnkuvYGaYE3olr'
            b'Ge7eZLsxGHiifTQr2j7I+cqs8ghAPLhuofyAQFdvc1t/u1L2Ye7XcI1EoT5ysxZ/nSwa1YfHHiVw9nZm42/9AIBvxdWkfsCr'
            b'Vqb8RzbGcUAIlTZy87dknw79G5KMbyF3GXzfYXJoSv8mcqg4/adyjINMCAE1oJvP7m5TyjCVO7PLFBpy96c6e7WfXbI85xMn'
            b'KVfuFda1wzUsr5CgFTvJ9gQA0Ck+q2nD++G2IYyR/8g3znxWWF9KtuGdud9k3C/Eo2xRqLaexdimsJLNp2/IBqzeEA5qMLx2'
            b'Sow5z/ZKWOs+8XmynTGg+tbsw2RbGfwY6QBqnWb5j9uLrciCxyS54Pt/F8FylPrxfUntATFZS4Rf5FeevGOj/8KqdsVHuRiH'
            b'xAAARryWQneBbR0QguTCIbTP1jvfgw3jo2S5umd+2pvnTCzPW4MO1W/P+s/Hl2ADUKNsOVN89Cbxk9TU6zXvZpL+unucPfmV'
            b'RfUYAyG6iyB0035TCVxE0Sdv67h6hlQTgx+T00RVn3rVyfffy04ZGKNmMbVdzQvS3vxa/KMFZfWoYe1PVz/JLdejJtfvzKJP'
            b'j76beev19Oum1wNJATUYNpwSq3UYAyG3yNnC+FVkOyPJgGXJDAdg6ySoAf3y6g9xB5Nyaq5Zaaa3T/1F4ZFpB14xN5LicQwG'
            b'sDPnTsLB3HKpGR/HNkppiyzuQE7yZeITr/BQ2abYdbEcUxa8+lOyA/S7K4qUD2z6AhxsYC8UVrbXLj7+1qJjW7NrrqHmHyff'
            b'rpQlF3w/4culH108oCJixFlY1x6Vkrn+Z7FZ34h/RGmLbPWJopj9F240WXLSI1EkX64oxnKAyuSMfPOgyfB9gmjJTCW1/kEO'
            b'4v7xdPzqYDffeaOmzwieFO0XDjlMBTWgVe11Vxpu/VqVf7muRGtOilOvahN+8WQ//gtjfOJFwrFerpDNMrVOf1vSlVMtTS9v'
            b'LGnGXng1hYDLHAuNy2hTavCH0/nw2KMFvN0NGPnvPdUlA0+JYwmDIOen98nb4CGfj0NhsHmjMY5GNoq8LN+C5LU8cZBrgB8/'
            b'JAiikdU1dD4wb76HUCgh0zE+yNLV0NRR/aB/QbM6wCMoCMWXJxC5+wu4bhw6y4XppNH3qXUaqVLWJG+tkTX1aC2MKzarAzyC'
            b'RaOK+E6BrlyhE4tJo3AZNKVWp9bpJQp1fVfv/Q6FVk/wp1CI4kLF2qftgk3JEwc9bReeANcXwQaCGtAGeWuDfLAcaqvW6cta'
            b'5WUWDYocDGccqe4OhjWODuBgWPN/w4N7aOKEyWYAAAAASUVORK5CYII='
        ),
        (
            b'iVBORw0KGgoAAAANSUhEUgAAACkAAAAUCAIAAACf5oPSAAABz0lEQVR4nMWWMWtUQRSFz7kzeWbZmEBiIRhQrBS0ENnCFNqI'
            b'lT/BMpAfoKCd+gNEhDRCSntbFSytgpBACtOoiwqCJGDImvAyM8fi6TPJ7kv2xSeeaph7h2/u3Ll3hpIAhCRvvPdi+cmbVW8M'
            b'SdirYvLB9Yt3r53PY8qcffr+ozP/sjvXOXZiGkqgoaZ8lYH8M9b+nTSjSvaQPMWgGBqLO0qXT00+vnkpCQRIzD1ffPdto9+T'
            b'5Mj4FF1lALXZEiZbWWd6qpwZy0b6j4FAiOnjs/u+PaEUuTtJR2YDCEkxKUpGEoiDEkAyJH19tVAXeQibhDMiwUgSB0RE5wEC'
            b'UgxDIsscHTFVpRQDSEjt0xdcewISqg5fAhm3NnsflpthAyBNimdnH42fu3Koc6+7snRnpthuA+xCKd+GklKkuYEOhSnl2+VM'
            b'7aJsUI3FbdkoaHSVwRQmy0abZEsJwPuF20PetV/jv2eXNdbrrtRZgkq2hKK3CKBwQGsfvqz7lwxme6Mzut9NxQ06RkneePLG'
            b'bJM9lcT6Vr74ea18SzbzHXL/yybAOztz66FrHa9LrWQ78u2X9atPX+/xM4a+ri5pZ2PNstb/+TvQeTrfMPsf/VV26ycIxswv'
            b'FH0MqgAAAABJRU5ErkJggg=='
        ),
    ),
}
_splash_app = None
_splash_marks = None


def not_configured_message():
    return tr('App nicht konfiguriert','App not configured')+'\n'+tr('Bitte im Webinterface einschalten.','Please enable in the web interface.')


def splash(screen,image,rect,shape,color,font_obj,vector,message,app=None):
    """Draw the approved 320x240 composition without filesystem access."""
    global _splash_app, _splash_marks
    if app != _splash_app or _splash_marks is None:
        _splash_marks = None
        _splash_app = app
        encoded = _COLORED_SPLASH_MARKS.get(app, (_SORA_WORDMARK, _MERO_MARK))
        _splash_marks = (image.load(binascii.a2b_base64(encoded[0])),
                         image.load(binascii.a2b_base64(encoded[1])))
    marks = _splash_marks
    # Explicitly reset a previous app's clip and paint the entire framebuffer.
    old_clip=screen.clip
    screen.clip=rect(0,0,320,240)
    try:
        if app=='hub':
            for i,key in enumerate(('music','room','print','timer')):
                _rect(screen,shape,i*80,0,80,240,color.rgb(*SPLASH_COLORS[key]))
        else:
            _rect(screen,shape,0,0,320,240,color.rgb(*SPLASH_COLORS.get(app,_BG)))
        screen.blit(marks[0],rect(32,62,256,52))
        if message:
            if '\n' in message:
                first,second=message.split('\n',1)
                _text(screen,image,rect,font_obj,vector,first,10,119,300,25,15,color.rgb(255,255,255),image.CENTER)
                _text(screen,image,rect,font_obj,vector,second,10,146,300,25,12,color.rgb(255,255,255),image.CENTER)
            else:
                _text(screen,image,rect,font_obj,vector,message,10,126,300,34,15,
                      color.rgb(255,255,255),image.CENTER)
        screen.blit(marks[1],rect(139,184,41,20))
    finally:
        screen.clip=old_clip


def release_splash():
    global _splash_marks, _splash_app
    _splash_marks=None
    _splash_app=None


class OrbitPresentation:
    """Independent 320x240 layout for physical keys: no touch assumptions.
    The existing OTA shared module remains the deployment boundary.
    """
    def __init__(self):
        self.spec=None
    def configure(self,data):
        if not isinstance(data,dict) or 'tufty_visual_theme' not in data:return False
        value=data.get('tufty_visual_theme')
        if not (isinstance(value,dict) and value.get('format')==1 and value.get('layout')=='console'):
            value=None
        if value:
            try:
                for k in ('background','foreground','muted','panel','track'):self.rgb(value['palette'][k])
                for k in ('music','room','print','timer'):self.rgb(value['accents'][k])
            except (ValueError,TypeError,KeyError):value=None
        if self.spec==value:return False
        self.spec=value
        return True
    @staticmethod
    def rgb(value):
        if not isinstance(value,str) or len(value)!=7 or value[0]!='#':raise ValueError('color')
        return tuple(int(value[i:i+2],16) for i in (1,3,5))
    def rack(self):
        return self.spec is not None and self.spec.get('id') in ('rack','lumen','velvet')
    def velvet(self):
        return self.spec is not None and self.spec.get('id')=='velvet'
    def led(self,color):
        if self.velvet():
            try:return color.rgb(*self.rgb(self.spec.get('led_color','#D3D8FF')))
            except (TypeError,ValueError):return color.rgb(211,216,255)
        return color.rgb(255,147,71)
    def rack_face(self,screen,shape,color,x,y,w,h,dark=False):
        if w<4 or h<4:return
        if self.velvet():
            radius=min(5,w//2,h//2)
            screen.pen=color.rgb(48,50,57);screen.shape(shape.rounded_rectangle(x,y,w,h,radius))
            screen.pen=color.rgb(14,15,18) if dark else color.rgb(33,34,39)
            screen.shape(shape.rounded_rectangle(x+1,y+1,w-2,h-2,max(1,radius-1)))
            return
        _rect(screen,shape,x,y,w,h,color.rgb(110,119,116))
        _rect(screen,shape,x+1,y+1,w-2,h-2,color.rgb(30,35,35) if dark else color.rgb(222,226,223))
        if dark:
            _rect(screen,shape,x+1,y+1,w-2,1,color.rgb(9,13,13))
            _rect(screen,shape,x+1,y+h-2,w-2,1,color.rgb(88,97,94))
    def pen(self,color,key,app=None):
        if self.velvet():
            return color.rgb(*self.rgb(self.spec['palette'][key] if app is None else self.spec['accents'][app]))
        if self.rack():
            rgb={'background':(29,34,34),'foreground':(226,230,227),'muted':(175,183,179),'panel':(37,43,43),'track':(82,91,88)}
            return color.rgb(*(rgb[key] if app is None else (255,147,71)))
        value=self.spec['palette'][key] if app is None else self.spec['accents'][app]
        return color.rgb(*self.rgb(value))
    def meter(self,screen,shape,color,x,y,w,h,ratio,app,adjustable=False,embedded=False):
        ratio=max(0,min(1,ratio));n=min(20,max(1,w//7))
        track=self.pen(color,'track');accent=self.pen(color,'',app)
        if self.velvet():
            if not embedded and x>=2 and y>=2 and x+w<=318 and y+h<=238:self.rack_face(screen,shape,color,x-2,y-2,w+4,h+4,True)
            n=min(32,max(1,w//7));radius=max(1,min(3,h//2-1,w//n//2-1))
            for i in range(n):
                cx=x+int((i+.5)*w/n);cy=y+h//2
                screen.pen=color.rgb(9,10,13);screen.shape(shape.circle(cx,cy,radius+1))
                screen.pen=self.led(color) if ratio*n>=i+.5 else color.rgb(83,88,97);screen.shape(shape.circle(cx,cy,radius))
            if adjustable:
                pos=x+min(w-2,max(0,int(w*ratio)-1))
                _rect(screen,shape,pos,y-2,2,h+4,self.pen(color,'foreground'))
            return
        if self.rack() and x>=2 and y>=2 and x+w<=318 and y+h<=238:self.rack_face(screen,shape,color,x-2,y-2,w+4,h+4,True)
        for i in range(n):
            l=x+i*w//n;r=x+(i+1)*w//n-(2 if i<n-1 else 0)
            _rect(screen,shape,l,y,r-l,h,track)
            fill=int((r-l)*max(0,min(1,ratio*n-i))+.5)
            if fill:_rect(screen,shape,l,y,fill,h,accent)
        if adjustable:
            pos=x+min(w-4,max(0,int(w*ratio)-2))
            _rect(screen,shape,pos,y-2,4,h+4,self.pen(color,'','timer'))
    def image_frame(self,screen,shape,color,x,y,w,h,app):
        if self.rack():self.rack_face(screen,shape,color,x,y,w,h,True);return
        accent=self.pen(color,'',app);blue=self.pen(color,'','room');bg=self.pen(color,'background')
        screen.pen=accent;screen.shape(shape.rounded_rectangle(x,y,w,h,8))
        screen.pen=blue;screen.shape(shape.rounded_rectangle(x+3,y+3,w-3,h-3,8))
        _rect(screen,shape,x+5,y+5,w-10,h-10,bg)
    def header(self,screen,image,rect,shape,color,badge,font_obj,vector,title,connected,battery,context=None):
        app='room' if 'ROOM' in title else 'print' if 'PRINT' in title else 'timer' if 'TIMER' in title else 'music'
        bg=self.pen(color,'background');ink=color.rgb(18,19,26);accent=self.pen(color,'',app)
        if self.rack():
            if self.velvet():
                _rect(screen,shape,0,0,320,24,bg)
                _rect(screen,shape,5,23,310,1,color.rgb(48,50,56))
                ink=self.pen(color,'foreground')
            else:self.rack_face(screen,shape,color,0,0,320,24)
            _text(screen,image,rect,font_obj,vector,'CURNT',7,0,86,24,20,ink,image.LEFT)
            try:dot_x=min(99,10+int(screen.measure_text('CURNT',20 if vector else 1)[0]))
            except Exception:dot_x=88
            screen.pen=color.rgb(25,26,30) if self.velvet() else color.rgb(60,64,61)
            screen.shape(shape.circle(dot_x,17,3))
            screen.pen=self.led(color) if connected else color.rgb(83,88,97)
            screen.shape(shape.circle(dot_x,17,2))
            name=str(context or '')
            if not connected:name='OFFLINE'
            if name:
                self.rack_face(screen,shape,color,105,2,147,20,True)
                _text(screen,image,rect,font_obj,vector,name,110,2,137,20,14,color.rgb(255,110,110) if not connected else accent,image.LEFT)
            self.rack_face(screen,shape,color,257,2,61,20,True)
            try:level,charging=battery if battery is not None else (badge.battery_level(),bool(badge.is_charging()))
            except Exception:level,charging=None,False
            if isinstance(level,(int,float)):
                _text(screen,image,rect,font_obj,vector,('%d%%'%level)+('+' if charging else ''),259,2,57,20,12,accent,image.CENTER)
            return
        elbow=color.rgb(204,119,129);blue=self.pen(color,'','room')
        # Compact horizontal instrument bar: Tufty's key locations and
        # 24-pixel header budget remain identical to Standard.
        _rect(screen,shape,0,0,320,24,bg)
        screen.pen=elbow;screen.shape(shape.circle(17,12,10))
        _rect(screen,shape,17,2,63,20,elbow)
        _text(screen,image,rect,font_obj,vector,'CURNT.',8,2,70,20,15,ink,image.CENTER)
        _rect(screen,shape,83,2,151,20,accent)
        _text(screen,image,rect,font_obj,vector,app.upper(),88,2,140,20,15,ink,image.RIGHT)
        _rect(screen,shape,237,2,55,20,blue)
        try:
            level,charging=battery if battery is not None else (badge.battery_level(),bool(badge.is_charging()))
        except Exception:level,charging=None,False
        if isinstance(level,(int,float)):
            _text(screen,image,rect,font_obj,vector,('%d%%'%level)+('+' if charging else ''),238,2,53,20,12,ink,image.CENTER)
        screen.pen=elbow;screen.shape(shape.circle(305,12,10));_rect(screen,shape,295,2,10,20,elbow)
        screen.pen=color.rgb(77,202,119) if connected else color.rgb(235,95,95);screen.shape(shape.circle(305,12,4))
    def footer(self,screen,image,rect,shape,color,font_obj,vector,app,labels,indicators=None):
        bg=self.pen(color,'background');ink=color.rgb(18,19,26);accent=self.pen(color,'',app)
        if self.rack():
            if self.velvet():
                _rect(screen,shape,0,210,320,30,bg)
                _rect(screen,shape,5,210,310,1,color.rgb(48,50,56))
                ink=self.pen(color,'foreground')
                for cx,label in zip((CONTROL_A_X,CONTROL_B_X,CONTROL_C_X),labels):
                    if label:
                        # Keep labels on actual physical-key positions; no
                        # enclosing bezel around the complete control bank.
                        self.rack_face(screen,shape,color,cx-47,213,94,25)
                        state=indicators.get(cx) if indicators else None
                        _text(screen,image,rect,font_obj,vector,label.upper(),cx-44,213,88,19 if state is not None else 25,12,ink,image.CENTER)
                        if state is not None:
                            screen.pen=color.rgb(9,10,13);screen.shape(shape.circle(cx,233,3))
                            screen.pen=self.led(color) if state else color.rgb(83,88,97);screen.shape(shape.circle(cx,233,2))
            else:
                self.rack_face(screen,shape,color,0,210,320,30)
                for cx,label in zip((CONTROL_A_X,CONTROL_B_X,CONTROL_C_X),labels):
                    if label:_text(screen,image,rect,font_obj,vector,label.upper(),cx-48,212,96,26,12,ink,image.CENTER)
            return
        _rect(screen,shape,0,210,320,30,bg)
        for cx,label in zip((CONTROL_A_X,CONTROL_B_X,CONTROL_C_X),labels):
            if not label:continue
            w=98;x=cx-w//2
            _rect(screen,shape,x,212,w,26,accent)
            _text(screen,image,rect,font_obj,vector,label.upper(),x+4,213,w-8,24,12,ink,image.CENTER)

orbit=OrbitPresentation()

def header(screen,image,rect,shape,color,badge,font_obj,vector,title,
           connected, now=None, battery=None, show_divider=True, context=None):
    """Dispatch a complete header to the selected native presentation."""
    if orbit.spec is not None:
        orbit.header(screen,image,rect,shape,color,badge,font_obj,vector,title,connected,battery,context)
        return
    white=color.rgb(255,255,255)
    muted=color.rgb(174,174,174)
    green=color.rgb(30,215,96)
    red=color.rgb(235,95,95)
    bg=color.rgb(*_BG)
    panel=color.rgb(40,40,40)
    screen.font=font_obj
    heading='CURNT '+str(title)
    for size in range(15,7,-1):
        sz=size if vector else 1
        try:
            heading_width=screen.measure_text(heading,sz)[0]
        except Exception:
            heading_width=len(heading)*8
        if heading_width<=251: break
    _text(screen,image,rect,font_obj,vector,heading,10,0,253,22,size,white,image.LEFT)

    try:
        if battery is None:
            level=badge.battery_level()
            charging=bool(badge.is_charging())
        else:
            level,charging=battery
    except Exception:
        level,charging=None,False
    ink=green if charging else red if level is not None and level<=20 else muted
    x,y,w,h=265,4,25,14
    screen.pen=ink
    screen.shape(shape.rounded_rectangle(x,y,w,h,2))
    screen.pen=bg
    screen.shape(shape.rounded_rectangle(x+1,y+1,w-2,h-2,1))
    _rect(screen,shape,x+w,y+4,3,6,ink)
    if isinstance(level,(int,float)) and 0<=level<=100:
        _rect(screen,shape,x+3,y+3,int((w-6)*level/100),h-6,ink)
    if charging:
        # Reuse MUSIC REMOTE's recognizable charging lightning bolt.
        screen.pen=bg
        screen.shape(shape.rounded_rectangle(x+8,y+1,9,h-2,1))
        screen.pen=green
        screen.shape(shape.custom([vec2(x+14,y+1),vec2(x+9,y+7),
            vec2(x+13,y+7),vec2(x+11,y+12),vec2(x+17,y+5),vec2(x+13,y+5)]))
    screen.pen=green if connected else red
    screen.shape(shape.circle(302,11,4))
    if show_divider:
        _rect(screen,shape,10,22,300,1,panel)


class AmbientBrightness:
    """Shared, non-blocking Tufty backlight driver (not framebuffer rendering).

    Brightness is device-owned and deliberately independent of the CURNT Hub's
    Wi-Fi/sleep lifecycle. Auto sensing is opt-in and only runs while awake.
    """
    def __init__(self, badge, setter, manual=0.5):
        import time
        self._time = time
        self._badge = badge
        self._setter = setter
        self.manual = max(0.05,min(1.0,float(manual)))
        self.enabled = False
        self.minimum = 0.10
        self.maximum = 1.0
        self.awake = True
        self.current = None
        self.last_sample = None
        self.failed = False
        self.on()

    def _apply(self, level):
        if self.failed or not self.awake and level != 0:
            return
        value = round(max(0.0,min(1.0,level)),3)
        if self.current is not None and abs(value-self.current) < 0.015:
            return
        try:
            self._setter(value)
            self.current = value
        except (NameError,AttributeError,OSError,RuntimeError,ValueError) as exc:
            self.failed = True
            print('CURNT auto-brightness unavailable:',type(exc).__name__)

    def configure(self, data, manual_key='brightness'):
        if not isinstance(data,dict):
            return
        manual = data.get(manual_key)
        if type(manual) in (float,int):
            if manual_key == 'display_brightness':
                value = float(manual)  # Music returns a 0..1 float.
            else:
                value = float(manual)/100.0
            if 0.05 <= value <= 1:
                self.manual = value
        lo = data.get('display_brightness_min')
        hi = data.get('display_brightness_max')
        if type(lo) is int and type(hi) is int and 5 <= lo <= hi <= 100:
            self.minimum, self.maximum = lo/100.0, hi/100.0
        if type(data.get('display_auto_brightness')) is bool:
            self.enabled = data['display_auto_brightness']
        if self.awake:
            if self.enabled:
                self.tick(self._time.ticks_ms(), force=True)
            else:
                self._apply(self.manual)

    def off(self):
        self.awake = False
        self.last_sample = None
        self._apply(0)

    def on(self):
        self.awake = True
        self.last_sample = None
        # First light sample is taken immediately on awake; while remote
        # settings are not received use the locally configured manual level.
        self._apply(self.manual)  # Sensor failure must never leave the screen black.
        if self.enabled:
            self.tick(self._time.ticks_ms(), force=True)

    def tick(self, now, force=False):
        if not self.enabled or not self.awake or self.failed:
            return
        if (not force and self.last_sample is not None
                and self._time.ticks_diff(now,self.last_sample) < 1500):
            return
        self.last_sample = now
        try:
            raw = self._badge.light_level()
            if type(raw) is not int or not 0 <= raw <= 65535:
                return
        except (AttributeError,RuntimeError,OSError,ValueError):
            return  # Keep the last brightness if the sensor is unavailable.
        # Raw ADC counts, not calibrated lux. Broad practical range deliberately
        # avoids saturating in normal daylight; hardware calibration is pending.
        fraction = max(0.0,min(1.0,(raw-800.0)/11200.0))
        fraction = fraction ** 0.5
        target = self.minimum + (self.maximum-self.minimum)*fraction
        # Low-pass smoothing + deadband, no display redraw or networking.
        level = target if self.current is None else self.current+(target-self.current)*0.38
        self._apply(level)


class HoldLightRamp:
    """Tufty case-LED feedback driven by the *real* held-button state.

    The owning app calls observe(key, now) on every input sample, where key is
    None on release/cancel. No separate animation, timer, thread or display
    redraw is scheduled. Disabled case lighting remains disabled.
    """
    DURATION_MS = 2000
    START = 0.10
    END = 0.80

    def __init__(self, badge, enabled=False, clock=None):
        if clock is None:
            import time as clock
        self.clock = clock
        self.setter = getattr(badge, 'caselights', None)
        self.enabled = bool(enabled)
        self.level_enabled = True  # A configured 0% level is effectively off.
        self.key = None
        self.started = None
        self.consumed = False
        self.last = None

    def configure(self, response):
        if isinstance(response, dict) and type(response.get('caselights_enabled')) is bool:
            self.enabled = response['caselights_enabled']
        brightness = response.get('caselights_brightness') if isinstance(response,dict) else None
        if type(brightness) in (float,int) and 0 <= brightness <= 1:
            self.level_enabled = brightness > 0
        if not self.enabled or not self.level_enabled:
            self.cancel()

    def cancel(self):
        self.key = None
        self.started = None
        self.consumed = False

    def observe(self, key, now):
        if not self.enabled or not self.level_enabled or self.setter is None or key is None:
            self.cancel()
            return
        if self.consumed:
            return  # Do not restart while a previously triggered key is held.
        if key != self.key:
            self.key = key
            self.started = now

    def level(self, normal, now):
        if self.enabled and self.level_enabled and self.key is not None and self.started is not None and not self.consumed:
            elapsed = max(0, min(self.DURATION_MS, self.clock.ticks_diff(now,self.started)))
            return self.START + (self.END-self.START) * elapsed / self.DURATION_MS
        return normal

    def _write(self, level):
        if not callable(self.setter):
            return
        # An NFC chase addresses the four Badgeware LEDs separately. The
        # standard/hold states still use one level for all four zones.
        try:
            if isinstance(level, (tuple, list)):
                if len(level) != 4:
                    return
                target = tuple(round(max(0.0, min(1.0, float(v))), 3) for v in level)
            else:
                target = round(max(0.0, min(1.0, float(level))), 3)
            if self.last == target:
                return
            if isinstance(target, tuple):
                self.setter(*target)
            else:
                self.setter(target)
            self.last = target
        except (OSError, RuntimeError, TypeError, ValueError, AttributeError):
            # Missing/failed optional LEDs must not block button commands.
            self.setter = None

    def render(self, normal, now):
        self._write(self.level(normal, now))

    def complete(self):
        """Show 80% at the triggering instant, before a blocking action."""
        if self.enabled and self.level_enabled and self.key is not None and not self.consumed:
            self._write(self.END)
            self.consumed = True
            return True
        return False


class NfcLightFeedback:
    """One 1.2-second four-zone chase per *presentation* of an NFC tag.

    This is a timed, non-blocking LED overlay, not a second LED writer. The
    four individual LED zones run in order; a brief all-on finale confirms
    the read. The caller restores its normal LED mode afterwards. The same UID
    stays quiet while presented; two consecutive misses re-arm it.
    """
    STEP_MS = 230
    CONFIRM_MS = 280
    TOTAL_MS = 4 * STEP_MS + CONFIRM_MS
    HIGH = 0.80

    def __init__(self, badge, enabled=False, clock=None):
        if clock is None:
            import time as clock
        self.clock = clock
        self.available = callable(getattr(badge, 'caselights', None))
        self.enabled = bool(enabled)
        self.level_enabled = True
        self.uid = None
        self.started = None
        self.misses = 0

    def configure(self, response):
        if not isinstance(response, dict):
            return
        if type(response.get('caselights_enabled')) is bool:
            self.enabled = response['caselights_enabled']
        brightness = response.get('caselights_brightness')
        if type(brightness) in (float, int) and 0 <= brightness <= 1:
            self.level_enabled = brightness > 0
        if not self.enabled or not self.level_enabled:
            self.started = None

    def detected(self, uid, now):
        """One event per tag placement, NOT one event per polling sample."""
        if not uid:
            return False
        uid = str(uid).replace(':', '').replace('-', '').upper()
        if self.uid == uid:
            return False
        self.uid = uid
        self.misses = 0
        if self.available and self.enabled and self.level_enabled:
            self.started = now
            return True
        self.started = None
        return False

    def sample(self, uid, now):
        """Observe the first UID read, even during USB debounce.

        Repeated samples never restart the chase. Two consecutive NFC misses
        indicate removal and allow a fresh chase for that tag next time.
        """
        if uid:
            self.misses = 0
            return self.detected(uid, now)
        if self.uid is not None:
            self.misses += 1
            if self.misses >= 2:
                self.absent()
        return False

    def absent(self):
        self.uid = None
        self.misses = 0

    def cancel(self):
        """App switch or display off: stop animating and forget the tag."""
        self.uid = None
        self.started = None
        self.misses = 0

    def busy(self, now):
        """Defer potentially blocking master requests behind the LED chase."""
        return (self.started is not None and self.available and self.enabled
                and self.level_enabled
                and 0 <= self.clock.ticks_diff(now, self.started) < self.TOTAL_MS)

    def level(self, normal, now):
        """Return a four-zone pattern during feedback, normal level otherwise.

        Badgeware accepts caselights(a,b,c,d), each a float in [0,1].
        The four 230-ms positions and 280-ms confirmation total 1200 ms.
        """
        if (self.started is None or not self.available or not self.enabled
                or not self.level_enabled):
            return normal
        elapsed = self.clock.ticks_diff(now, self.started)
        if elapsed < 0 or elapsed >= self.TOTAL_MS:
            self.started = None
            return normal
        if elapsed >= 4 * self.STEP_MS:
            return (self.HIGH, self.HIGH, self.HIGH, self.HIGH)
        current = elapsed // self.STEP_MS
        return tuple(self.HIGH if i == current else 0.0 for i in range(4))

# The master owns the language. Persist only its last valid setting, independently
# of shared configuration/app updates. The temporary file is also recoverable
# if power is lost between removing the old FAT entry and renaming the new one.
_LANGUAGE_PATH = '/curnt_language.dat'


def _read_language(path):
    try:
        with open(path, 'r') as f:
            value = f.read(4)
        if value in ('en\n', 'de\n'):
            return value[:2]
    except (OSError, ValueError):
        pass
    return None


def _load_language():
    return _read_language(_LANGUAGE_PATH + '.tmp') or _read_language(_LANGUAGE_PATH)


def _commit_language_temp():
    import os
    tmp = _LANGUAGE_PATH + '.tmp'
    try:
        os.rename(tmp, _LANGUAGE_PATH)
    except OSError:
        # FAT may refuse to rename over an existing entry. Keep the fully
        # written temporary record readable until the final rename succeeds.
        try:
            os.remove(_LANGUAGE_PATH)
        except OSError:
            pass
        os.rename(tmp, _LANGUAGE_PATH)


def _save_language(value):
    import os
    tmp = _LANGUAGE_PATH + '.tmp'
    try:
        # Never overwrite the only valid record after an interrupted rename.
        if _read_language(tmp):
            _commit_language_temp()
        with open(tmp, 'w') as f:
            f.write(value + '\n')
        if _read_language(tmp) != value:
            return False
        sync = getattr(os, 'sync', None)
        if sync:
            sync()
        try:
            _commit_language_temp()
        except OSError:
            # The verified temporary record is itself a valid durable cache.
            pass
        if sync:
            sync()
        return _load_language() == value
    except (OSError, ValueError):
        return False


_saved_language = _load_language()
_language = _saved_language or 'en'


def language():
    return _language


def apply_language(data):
    global _language, _saved_language
    import curnt_power
    curnt_power.power.configure(data)
    theme_changed=orbit.configure(data)
    value = data.get('language') if isinstance(data, dict) else None
    if value not in ('en', 'de'):
        return theme_changed
    changed = value != _language or theme_changed
    _language = value
    if value != _saved_language and _save_language(value):
        _saved_language = value
    return changed


def tr(de, en):
    return en if _language == 'en' else de
