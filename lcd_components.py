#!/usr/bin/env python3
import smbus
import time

class LCD:
    I2C_ADDR = 0x27
    LCD_WIDTH = 20
    LCD_CHR = 1
    LCD_CMD = 0
    LCD_LINE_1 = 0x80
    LCD_LINE_2 = 0xC0
    LCD_LINE_3 = 0x94
    LCD_LINE_4 = 0xD4
    LCD_BACKLIGHT = 0x08
    ENABLE = 0b00000100
    bus = smbus.SMBus(3)  # I2C para Orange Pi

    @classmethod
    def lcd_byte(cls, bits, mode):
        bits_high = mode | (bits & 0xF0) | cls.LCD_BACKLIGHT
        bits_low = mode | ((bits << 4) & 0xF0) | cls.LCD_BACKLIGHT
        cls.bus.write_byte(cls.I2C_ADDR, bits_high)
        cls.lcd_toggle_enable(bits_high)
        cls.bus.write_byte(cls.I2C_ADDR, bits_low)
        cls.lcd_toggle_enable(bits_low)

    @classmethod
    def lcd_toggle_enable(cls, bits):
        time.sleep(0.0005)
        cls.bus.write_byte(cls.I2C_ADDR, (bits | cls.ENABLE))
        time.sleep(0.0005)
        cls.bus.write_byte(cls.I2C_ADDR, (bits & ~cls.ENABLE))
        time.sleep(0.0005)

    @classmethod
    def lcd_init(cls):
        cls.lcd_byte(0x33, cls.LCD_CMD)
        cls.lcd_byte(0x32, cls.LCD_CMD)
        cls.lcd_byte(0x06, cls.LCD_CMD)
        cls.lcd_byte(0x0C, cls.LCD_CMD)
        cls.lcd_byte(0x28, cls.LCD_CMD)
        cls.lcd_byte(0x01, cls.LCD_CMD)
        time.sleep(0.005)

    @classmethod
    def lcd_message(cls, message, line):
        message = message.ljust(cls.LCD_WIDTH, " ")
        cls.lcd_byte(line, cls.LCD_CMD)
        for char in message:
            cls.lcd_byte(ord(char), cls.LCD_CHR)

    @classmethod
    def update_display(cls, line1="", line2="", line3="", line4=""):
        """Actualiza el display completo. Limpia y escribe las líneas especificadas"""
        cls.lcd_byte(0x01, cls.LCD_CMD)  # Limpiar pantalla
        time.sleep(0.005)

        if line1: cls.lcd_message(line1, cls.LCD_LINE_1)
        if line2: cls.lcd_message(line2, cls.LCD_LINE_2)
        if line3: cls.lcd_message(line3, cls.LCD_LINE_3)
        if line4: cls.lcd_message(line4, cls.LCD_LINE_4)