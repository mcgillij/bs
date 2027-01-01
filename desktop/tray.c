// Linux StatusNotifierItem and a flat DBusMenu. All callbacks run on Blood's
// main thread when the session bus descriptor is readable.
#include <systemd/sd-bus.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define ITEM "/StatusNotifierItem"
#define SNI "org.kde.StatusNotifierItem"
#define WATCHER "org.kde.StatusNotifierWatcher"
#define WATCH_PATH "/StatusNotifierWatcher"
#define MENU "/Menu"
#define DBM "com.canonical.dbusmenu"
#define PROPS "org.freedesktop.DBus.Properties"
#define TRY(call) do { int r_ = (call); if (r_ < 0) return r_; } while (0)
#define PUBLIC SD_BUS_VTABLE_UNPRIVILEGED
#define CONST SD_BUS_VTABLE_PROPERTY_CONST

enum { TOGGLE = 1, PAUSE, REFRESH, CYCLE, QUIT };
static sd_bus *bus;
static sd_bus_slot *registration, *host_query;
static int registered, hosted, action, hidden, paused;
static uint32_t revision = 1;
static char tooltip[512] = "blood_storm", rate[80] = "Refresh: 1s";
static const char *labels[] = {"", "Hide blood_storm", "Pause", "Refresh now", rate, "Quit blood_storm"};

enum { N = 32, LEVELS = 96 }; // 24 interior pixels, four subsamples per axis.
static int level;
static uint8_t pixels[N*N*4];

// Tangent sides meet a circular base. Insetting the contour by two
// pixels keeps the outline visible even when the CPU is completely idle.
static int in_drop(double x, double y, double radius) {
    const double slope = 10.5 / 19.0;
    if (y < 20 - radius*slope)
        return (x < 0 ? -x : x)*0.8334 + (20-y)*slope <= radius;
    return x*x + (y-20)*(y-20) <= radius*radius;
}

static void paint_drop(int fill) {
    const double surface = 28.5 - fill * 0.25;
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) {
        int rim = 0, liquid = 0;
        for (int k = 0; k < 16; k++) {
            double dx = x + (k%4 + .5)/4 - 16, dy = y + (k/4 + .5)/4;
            if (!in_drop(dx,dy,10.5)) continue;
            if (!in_drop(dx,dy,8.5)) rim++;
            else if (dy >= surface) liquid++;
        }
        // Straight-alpha ARGB32, in network byte order.
        uint8_t *p = pixels + 4*(y*N+x);
        int n = rim + liquid;
        p[0] = n*255/16;
        p[1] = n ? (255*rim + 220*liquid)/n : 0;
        p[2] = n ? (88*rim + 31*liquid)/n : 0;
        p[3] = n ? (106*rim + 58*liquid)/n : 0;
    }
}

static int icon(sd_bus_message *reply) {
    static int painted = -1;
    if (painted != level) {
        paint_drop(level);
        painted = level;
    }
    TRY(sd_bus_message_open_container(reply,'a',"(iiay)"));
    TRY(sd_bus_message_open_container(reply,'r',"iiay"));
    TRY(sd_bus_message_append(reply,"ii",N,N));
    TRY(sd_bus_message_append_array(reply,'y',pixels,sizeof pixels));
    TRY(sd_bus_message_close_container(reply));
    return sd_bus_message_close_container(reply);
}

static int property(sd_bus *b, const char *path, const char *iface, const char *key,
                    sd_bus_message *m, void *data, sd_bus_error *error) {
    if (!strcmp(key,"IconPixmap")) return icon(m);
    if (!strcmp(key,"ToolTip")) return sd_bus_message_append(m,"(sa(iiay)ss)","",0,"blood_storm",tooltip);
    if (!strcmp(key,"Menu")) return sd_bus_message_append(m,"o",MENU);
    if (!strcmp(key,"ItemIsMenu")) return sd_bus_message_append(m,"b",0);
    if (!strcmp(key,"Version")) return sd_bus_message_append(m,"u",3u);
    if (!strcmp(key,"IconThemePath")) return sd_bus_message_append(m,"as",0);
    const char *value = "";
    if (!strcmp(key,"Category")) value = "SystemServices";
    if (!strcmp(key,"Id")) value = "blood_storm";
    if (!strcmp(key,"Title")) value = "blood_storm";
    if (!strcmp(key,"Status")) value = !strcmp(iface,SNI) ? "Active" : "normal";
    if (!strcmp(key,"TextDirection")) value = "ltr";
    return sd_bus_message_append(m,"s",value);
}

static int activate(sd_bus_message *m, void *data, sd_bus_error *error) {
    action = TOGGLE;
    return sd_bus_reply_method_return(m,"");
}

static const sd_bus_vtable item_table[] = {
    SD_BUS_VTABLE_START(0),
    SD_BUS_PROPERTY("Category","s",property,0,CONST),
    SD_BUS_PROPERTY("Id","s",property,0,CONST),
    SD_BUS_PROPERTY("Title","s",property,0,CONST),
    SD_BUS_PROPERTY("Status","s",property,0,CONST),
    SD_BUS_PROPERTY("IconName","s",property,0,CONST),
    SD_BUS_PROPERTY("IconPixmap","a(iiay)",property,0,SD_BUS_VTABLE_PROPERTY_EMITS_CHANGE),
    SD_BUS_SIGNAL("NewIcon","",0),
    SD_BUS_PROPERTY("ItemIsMenu","b",property,0,CONST),
    SD_BUS_PROPERTY("Menu","o",property,0,CONST),
    SD_BUS_PROPERTY("ToolTip","(sa(iiay)ss)",property,0,SD_BUS_VTABLE_PROPERTY_EMITS_CHANGE),
    SD_BUS_SIGNAL("NewToolTip","",0),
    SD_BUS_METHOD("Activate","ii","",activate,PUBLIC),
    SD_BUS_VTABLE_END
};

static int attributes(sd_bus_message *m, int id) {
    TRY(sd_bus_message_open_container(m,'a',"{sv}"));
    if (id == 0) {
        TRY(sd_bus_message_append(m,"{sv}","children-display","s","submenu"));
    } else {
        TRY(sd_bus_message_append(m,"{sv}","label","s",labels[id]));
        TRY(sd_bus_message_append(m,"{sv}","enabled","b",1));
        TRY(sd_bus_message_append(m,"{sv}","visible","b",1));
    }
    return sd_bus_message_close_container(m);
}

#define NODE "(ia{sv}av)"
static int layout(sd_bus_message *m, int id, int depth) {
    TRY(sd_bus_message_open_container(m,'r',"ia{sv}av"));
    TRY(sd_bus_message_append(m,"i",id));
    TRY(attributes(m,id));
    TRY(sd_bus_message_open_container(m,'a',"v"));
    if (!id && depth != 0) for (int i = TOGGLE; i <= QUIT; i++) {
        TRY(sd_bus_message_open_container(m,'v',NODE));
        TRY(layout(m,i,0));
        TRY(sd_bus_message_close_container(m));
    }
    TRY(sd_bus_message_close_container(m));
    return sd_bus_message_close_container(m);
}

static int menu_read(sd_bus_message *m, void *data, sd_bus_error *error) {
    sd_bus_message *reply __attribute__((cleanup(sd_bus_message_unrefp))) = NULL;
    TRY(sd_bus_message_new_method_return(m,&reply));
    if (sd_bus_message_is_method_call(m,DBM,"GetLayout")) {
        int id, depth;
        TRY(sd_bus_message_read(m,"ii",&id,&depth));
        if (id < 0 || id > QUIT) return -EINVAL;
        TRY(sd_bus_message_append(reply,"u",revision));
        TRY(layout(reply,id,depth));
    } else {
        const void *ids;
        size_t size;
        TRY(sd_bus_message_read_array(m,'i',&ids,&size));
        TRY(sd_bus_message_open_container(reply,'a',"(ia{sv})"));
        for (int id = 0; id <= QUIT; id++) {
            size_t i = 0;
            while (i < size/4 && ((const int32_t *)ids)[i] != id) i++;
            if (size && i == size/4) continue;
            TRY(sd_bus_message_open_container(reply,'r',"ia{sv}"));
            TRY(sd_bus_message_append(reply,"i",id));
            TRY(attributes(reply,id));
            TRY(sd_bus_message_close_container(reply));
        }
        TRY(sd_bus_message_close_container(reply));
    }
    return sd_bus_send(NULL,reply,NULL);
}

static int event(sd_bus_message *m, void *data, sd_bus_error *error) {
    int group = sd_bus_message_is_method_call(m,DBM,"EventGroup");
    if (group) TRY(sd_bus_message_enter_container(m,'a',"(isvu)"));
    do {
        if (group) {
            int r = sd_bus_message_enter_container(m,'r',"isvu");
            if (r <= 0) { if (r < 0) return r; break; }
        }
        int id;
        const char *name;
        TRY(sd_bus_message_read(m,"is",&id,&name));
        if (!strcmp(name,"clicked") && id >= TOGGLE && id <= QUIT) action = id;
        TRY(sd_bus_message_skip(m,"vu"));
        if (group) TRY(sd_bus_message_exit_container(m));
    } while (group);
    return group ? sd_bus_reply_method_return(m,"ai",0) : sd_bus_reply_method_return(m,"");
}

static int about(sd_bus_message *m, void *data, sd_bus_error *error) {
    if (sd_bus_message_is_method_call(m,DBM,"AboutToShowGroup"))
        return sd_bus_reply_method_return(m,"aiai",0,0);
    return sd_bus_reply_method_return(m,"b",0);
}

static const sd_bus_vtable menu_table[] = {
    SD_BUS_VTABLE_START(0),
    SD_BUS_PROPERTY("Version","u",property,0,CONST),
    SD_BUS_PROPERTY("TextDirection","s",property,0,CONST),
    SD_BUS_PROPERTY("Status","s",property,0,CONST),
    SD_BUS_PROPERTY("IconThemePath","as",property,0,CONST),
    SD_BUS_METHOD("GetLayout","iias","u" NODE,menu_read,PUBLIC),
    SD_BUS_METHOD("GetGroupProperties","aias","a(ia{sv})",menu_read,PUBLIC),
    SD_BUS_METHOD("Event","isvu","",event,PUBLIC),
    SD_BUS_METHOD("EventGroup","a(isvu)","ai",event,PUBLIC),
    SD_BUS_METHOD("AboutToShow","i","b",about,PUBLIC),
    SD_BUS_METHOD("AboutToShowGroup","ai","aiai",about,PUBLIC),
    SD_BUS_SIGNAL("LayoutUpdated","ui",0),
    SD_BUS_VTABLE_END
};

static int host_reply(sd_bus_message *m, void *data, sd_bus_error *error) {
    int present = 0;
    hosted = sd_bus_message_read(m,"v","b",&present) > 0 && present;
    return 0;
}

static int query_host(sd_bus_message *m, void *data, sd_bus_error *error) {
    host_query = sd_bus_slot_unref(host_query);
    if (sd_bus_call_method_async(bus,&host_query,WATCHER,WATCH_PATH,PROPS,"Get",
            host_reply,NULL,"ss",WATCHER,"IsStatusNotifierHostRegistered") < 0)
        hosted = 0;
    return 0;
}

static int registered_reply(sd_bus_message *m, void *data, sd_bus_error *error) {
    registered = !sd_bus_message_is_method_error(m,NULL);
    if (registered) query_host(m,NULL,NULL);
    return 0;
}

static void register_item(void) {
    registered = hosted = 0;
    registration = sd_bus_slot_unref(registration);
    host_query = sd_bus_slot_unref(host_query);
    sd_bus_call_method_async(bus,&registration,WATCHER,WATCH_PATH,WATCHER,
        "RegisterStatusNotifierItem",registered_reply,NULL,"s",ITEM);
}

static int owner_changed(sd_bus_message *m, void *data, sd_bus_error *error) {
    const char *name, *old, *owner;
    TRY(sd_bus_message_read(m,"sss",&name,&old,&owner));
    registered = hosted = 0;
    registration = sd_bus_slot_unref(registration);
    host_query = sd_bus_slot_unref(host_query);
    if (*owner) register_item();
    return 0;
}

void blood_storm_tray_close(void) {
    registration = sd_bus_slot_unref(registration);
    host_query = sd_bus_slot_unref(host_query);
    bus = sd_bus_flush_close_unref(bus);
    registered = hosted = action = 0;
}

static int export_objects(void) {
    TRY(sd_bus_add_object_vtable(bus,NULL,ITEM,SNI,item_table,NULL));
    return sd_bus_add_object_vtable(bus,NULL,MENU,DBM,menu_table,NULL);
}

int32_t blood_storm_tray_open(void) {
    if (sd_bus_open_user(&bus) < 0 || export_objects() < 0 ||
        sd_bus_add_match(bus,NULL,"type='signal',sender='org.freedesktop.DBus',"
            "interface='org.freedesktop.DBus',member='NameOwnerChanged',arg0='" WATCHER "'",
            owner_changed,NULL) < 0 ||
        sd_bus_match_signal(bus,NULL,WATCHER,WATCH_PATH,WATCHER,"StatusNotifierHostRegistered",query_host,NULL) < 0 ||
        sd_bus_match_signal(bus,NULL,WATCHER,WATCH_PATH,WATCHER,"StatusNotifierHostUnregistered",query_host,NULL) < 0) {
        blood_storm_tray_close();
        return -1;
    }
    register_item();
    sd_bus_flush(bus);
    return sd_bus_get_fd(bus);
}

int32_t blood_storm_tray_ready(void) { return registered && hosted; }

// Drain pending messages before waiting. Stop at each actionable request so
// successive clicks cannot overwrite each other. A lost bus forces a restore.
int32_t blood_storm_tray_next(uint64_t timeout_ms) {
    if (!bus) return -1;
    for (;;) {
        int r = sd_bus_process(bus,NULL);
        if (r < 0) break;
        if (action || !r) {
            if (sd_bus_flush(bus) < 0) break;
            if (action || !timeout_ms || !blood_storm_tray_ready()) {
                int result = action;
                action = 0;
                return result;
            }
            if (sd_bus_wait(bus,timeout_ms*1000) < 0) break;
            timeout_ms = 0;
        }
    }
    blood_storm_tray_close();
    return -1;
}

// Copy a tooltip into the fixed buffer. Oversized updates are truncated at a
// valid UTF-8 boundary and marked with an ASCII ellipsis, so they still update
// the stored value instead of being silently ignored.
static size_t set_tooltip_text(char *out, size_t cap, const uint8_t *text, size_t len) {
    size_t limit = cap - 1;
    if (len <= limit) {
        if (len) memcpy(out,text,len);
        out[len] = 0;
        return len;
    }
    size_t suffix = 3;
    size_t take = limit > suffix ? limit - suffix : 0;
    while (take > 0 && (text[take] & 0xc0) == 0x80) take--;
    if (take) memcpy(out,text,take);
    if (limit >= suffix) {
        memcpy(out + take,"...",suffix);
        take += suffix;
    }
    out[take] = 0;
    return take;
}

void blood_storm_tray_update(int32_t hide, int32_t pause, int64_t seconds, int64_t next, uint64_t cpu,
                     const uint8_t *text, size_t len) {
    if (!bus) return;
    // CPU is in tenths of a percent. Avoid traffic for unchanged pixels.
    int target = cpu >= 1000 ? LEVELS : (int)((cpu*LEVELS + 500)/1000);
    if (level != target) {
        level = target;
        if (registered) {
            sd_bus_emit_properties_changed(bus,ITEM,SNI,"IconPixmap",NULL);
            sd_bus_emit_signal(bus,ITEM,SNI,"NewIcon","");
        }
    }
    char value[sizeof rate];
    snprintf(value,sizeof value,"Refresh: %llds  →  %llds",(long long)seconds,(long long)next);
    if (hidden != hide || paused != pause || strcmp(rate,value)) {
        hidden = hide;
        paused = pause;
        labels[TOGGLE] = hide ? "Show blood_storm" : "Hide blood_storm";
        labels[PAUSE] = pause ? "Resume" : "Pause";
        strcpy(rate,value);
        sd_bus_emit_signal(bus,MENU,DBM,"LayoutUpdated","ui",++revision,0);
    }
    char next_tooltip[sizeof tooltip];
    size_t length = set_tooltip_text(next_tooltip,sizeof next_tooltip,text,len);
    if (strlen(tooltip) != length || (length && memcmp(next_tooltip,tooltip,length))) {
        memcpy(tooltip,next_tooltip,length + 1);
        if (registered) {
            sd_bus_emit_properties_changed(bus,ITEM,SNI,"ToolTip",NULL);
            sd_bus_emit_signal(bus,ITEM,SNI,"NewToolTip","");
        }
    }
    sd_bus_flush(bus);
}
