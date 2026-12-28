#include <stdio.h>
#include <vterm.h>
int main() {
  VTerm *t = vterm_new(21, 112);
  vterm_set_utf8(t, 1);
  VTermScreen *s = vterm_obtain_screen(t);
  vterm_screen_enable_altscreen(s, 1);
  vterm_screen_reset(s, 1);
  char buf[262144];
  size_t n = fread(buf, 1, sizeof buf, stdin);
  vterm_input_write(t, buf, n);
  vterm_screen_flush_damage(s);
  puts("<svg xmlns='http://www.w3.org/2000/svg' width='1392' height='636' "
       "font-family='JetBrainsMono Nerd Font Mono' font-size='20'><rect "
       "width='100%' height='100%' fill='#0f1216'/>");
  for (int y = 0; y < 21; y++)
    for (int x = 0; x < 112; x++) {
      VTermScreenCell c;
      vterm_screen_get_cell(s, (VTermPos){y, x}, &c);
      int a = 24 + x * 12, b = 24 + y * 28;
      if (!VTERM_COLOR_IS_DEFAULT_BG(&c.bg))
        printf(
            "<rect x='%d' y='%d' width='12' height='28' fill='#%02x%02x%02x'/>",
            a, b, c.bg.rgb.red, c.bg.rgb.green, c.bg.rgb.blue);
      if (c.chars[0] > 32 && c.chars[0] < 0x110000)
        printf("<text x='%d' y='%d' fill='#%02x%02x%02x' "
               "font-weight='%d'>&#%u;</text>",
               a, b + 21, c.fg.rgb.red, c.fg.rgb.green, c.fg.rgb.blue,
               c.attrs.bold ? 700 : 400, c.chars[0]);
    }
  puts("</svg>");
  vterm_free(t);
}
