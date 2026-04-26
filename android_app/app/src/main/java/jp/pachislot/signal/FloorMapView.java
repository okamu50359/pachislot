package jp.pachislot.signal;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.text.TextPaint;
import android.util.AttributeSet;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class FloorMapView extends View {
    private final Paint backgroundPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint imagePaint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Paint highlightPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final TextPaint textPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);

    private JSONObject storePayload;
    private JSONObject floorMap;
    private final List<Bitmap> floorBitmaps = new ArrayList<>();
    private final Map<String, SeatArea> coordinates = new HashMap<>();
    private final RectF imageBounds = new RectF();

    private OnSeatTapListener seatTapListener;
    private ScaleGestureDetector scaleDetector;
    private boolean zoomEnabled = false;
    private float zoomScale = 1f;
    private float panX = 0f;
    private float panY = 0f;
    private float touchDownX = 0f;
    private float touchDownY = 0f;
    private float lastTouchX = 0f;
    private float lastTouchY = 0f;
    private boolean dragging = false;
    private boolean touchMoved = false;

    private final int paper = 0xFFFFFFFF;
    private final int sectionPaper = 0xFFFBF9F4;
    private final int softBlue = 0xFFEAF2F8;
    private final int aisleTint = 0xFFF3EDE3;
    private final int line = 0xFFE4DED2;
    private final int ink = 0xFF17202A;
    private final int muted = 0xFF7A8790;
    private final int gold = 0xFFFFC400;
    private final int silver = 0xFFC0C7D1;
    private final int bronze = 0xFFCD7F32;
    private final int red = 0xFFE53935;
    private final int navy = 0xFF1A365D;
    private final int electricBlue = 0xFF2E43FF;
    private final int normal = 0xFFF1F3F5;

    public FloorMapView(Context context) {
        super(context);
        init();
    }

    public FloorMapView(Context context, AttributeSet attrs) {
        super(context, attrs);
        init();
    }

    public void setPayload(JSONObject storePayload) {
        this.storePayload = storePayload;
        this.floorMap = storePayload == null ? null : storePayload.optJSONObject("floor_map");
        this.floorBitmaps.clear();
        this.coordinates.clear();
        this.imageBounds.setEmpty();
        resetZoom();
        loadFloorAssets();
        invalidate();
    }

    public void setZoomEnabled(boolean zoomEnabled) {
        this.zoomEnabled = zoomEnabled;
        resetZoom();
        invalidate();
    }

    public void resetViewport() {
        resetZoom();
        invalidate();
    }

    public void stepZoom(float factor) {
        if (!zoomEnabled) {
            return;
        }
        float previousScale = zoomScale;
        float nextScale = Math.max(1f, Math.min(previousScale * factor, 8f));
        float focusX = getWidth() / 2f;
        float focusY = getHeight() / 2f;
        if (imageBounds.width() > 0f && imageBounds.height() > 0f && previousScale > 0f) {
            float[] contentPoint = unprojectTouch(focusX, focusY, previousScale, panX, panY);
            zoomScale = nextScale;
            panX = focusX - projectX(contentPoint[0], zoomScale);
            panY = focusY - projectY(contentPoint[1], zoomScale);
        } else {
            zoomScale = nextScale;
        }
        clampPan();
        invalidate();
    }

    public void setOnSeatTapListener(OnSeatTapListener seatTapListener) {
        this.seatTapListener = seatTapListener;
    }

    private void init() {
        backgroundPaint.setColor(paper);

        strokePaint.setStyle(Paint.Style.STROKE);
        strokePaint.setStrokeWidth(dp(1));
        strokePaint.setColor(line);

        textPaint.setColor(ink);
        textPaint.setTextAlign(Paint.Align.CENTER);
        textPaint.setTextSize(dp(10));

        scaleDetector = new ScaleGestureDetector(getContext(), new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override
            public boolean onScale(ScaleGestureDetector detector) {
                touchMoved = true;
                float previousScale = zoomScale;
                float nextScale = Math.max(1f, Math.min(zoomScale * detector.getScaleFactor(), 8f));
                if (imageBounds.width() > 0f && imageBounds.height() > 0f && previousScale > 0f) {
                    float[] contentPoint = unprojectTouch(
                            detector.getFocusX(),
                            detector.getFocusY(),
                            previousScale,
                            panX,
                            panY
                    );
                    zoomScale = nextScale;
                    panX = detector.getFocusX() - projectX(contentPoint[0], zoomScale);
                    panY = detector.getFocusY() - projectY(contentPoint[1], zoomScale);
                } else {
                    zoomScale = nextScale;
                }
                clampPan();
                invalidate();
                return true;
            }
        });
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        RectF bounds = new RectF(0, 0, getWidth(), getHeight());
        canvas.drawRoundRect(bounds, dp(22), dp(22), backgroundPaint);
        canvas.drawRoundRect(bounds, dp(22), dp(22), strokePaint);

        if (floorMap == null) {
            drawEmpty(canvas, "No floor map data.");
            return;
        }

        canvas.save();
        canvas.clipRect(bounds);
        if (zoomEnabled) {
            clampPan();
            canvas.translate(panX, panY);
            canvas.scale(zoomScale, zoomScale, getWidth() / 2f, getHeight() / 2f);
        }

        if (isSchematicLayout()) {
            drawStoreSchematic(canvas);
        } else if (!floorBitmaps.isEmpty()) {
            RectF imageRect = drawFloorImages(canvas);
            drawPredictionFrames(canvas, imageRect);
            if (coordinates.isEmpty()) {
                drawCoordinateNotice(canvas, imageRect);
            }
        } else {
            drawGridOnly(canvas);
        }
        canvas.restore();
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        if (!zoomEnabled && seatTapListener == null) {
            return super.onTouchEvent(event);
        }

        if (zoomEnabled) {
            getParent().requestDisallowInterceptTouchEvent(true);
            scaleDetector.onTouchEvent(event);
        }

        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                touchDownX = event.getX();
                touchDownY = event.getY();
                lastTouchX = event.getX();
                lastTouchY = event.getY();
                dragging = true;
                touchMoved = false;
                return true;
            case MotionEvent.ACTION_MOVE:
                if (Math.abs(event.getX() - touchDownX) > dp(8)
                        || Math.abs(event.getY() - touchDownY) > dp(8)) {
                    touchMoved = true;
                }
                if (zoomEnabled && dragging && !scaleDetector.isInProgress()) {
                    panX += event.getX() - lastTouchX;
                    panY += event.getY() - lastTouchY;
                    lastTouchX = event.getX();
                    lastTouchY = event.getY();
                    clampPan();
                    invalidate();
                }
                return true;
            case MotionEvent.ACTION_POINTER_DOWN:
                touchMoved = true;
                return true;
            case MotionEvent.ACTION_POINTER_UP:
                touchMoved = true;
                if (event.getPointerCount() > 1) {
                    int nextIndex = event.getActionIndex() == 0 ? 1 : 0;
                    lastTouchX = event.getX(nextIndex);
                    lastTouchY = event.getY(nextIndex);
                }
                return true;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                boolean handledSeatTap = event.getActionMasked() == MotionEvent.ACTION_UP
                        && !touchMoved
                        && handleSeatTap(event.getX(), event.getY());
                dragging = false;
                if (zoomEnabled) {
                    getParent().requestDisallowInterceptTouchEvent(false);
                }
                if (handledSeatTap) {
                    return true;
                }
                performClick();
                return true;
            default:
                return true;
        }
    }

    @Override
    public boolean performClick() {
        super.performClick();
        return true;
    }

    private boolean isSchematicLayout() {
        return floorMap != null && "store_schematic".equals(floorMap.optString("layout_type"));
    }

    private void drawStoreSchematic(Canvas canvas) {
        coordinates.clear();

        float outerPadding = dp(10);
        RectF contentRect = new RectF(
                outerPadding,
                outerPadding,
                Math.max(outerPadding, getWidth() - outerPadding),
                Math.max(outerPadding, getHeight() - outerPadding)
        );
        imageBounds.set(contentRect);

        if (isUenoStore()) {
            drawUenoSchematic(canvas, contentRect);
            return;
        }

        float sectionGap = dp(10);

        float leftWidth = contentRect.width() * 0.68f;
        RectF secondFloorRect = new RectF(
                contentRect.left,
                contentRect.top,
                contentRect.left + leftWidth - sectionGap / 2f,
                contentRect.bottom
        );
        RectF thirdFloorRect = new RectF(
                secondFloorRect.right + sectionGap,
                contentRect.top,
                contentRect.right,
                contentRect.bottom
        );

        drawFloorSection(canvas, secondFloorRect, "2F", "2", 32, 3);
        drawFloorSection(canvas, thirdFloorRect, "3F", "3", 20, 2);
    }

    private boolean isUenoStore() {
        return storePayload != null && "espace_ueno_shinkan".equals(storePayload.optString("store_id"));
    }

    private void drawUenoSchematic(Canvas canvas, RectF contentRect) {
        float gap = dp(12);
        float secondHeight = contentRect.height() * 0.56f;
        RectF secondFloorRect = new RectF(
                contentRect.left,
                contentRect.top,
                contentRect.right,
                contentRect.top + secondHeight - gap / 2f
        );
        RectF thirdFloorRect = new RectF(
                contentRect.left,
                secondFloorRect.bottom + gap,
                contentRect.right,
                contentRect.bottom
        );

        drawUenoFloor(canvas, secondFloorRect, "2F", buildUenoSecondFloorSpecs());
        drawUenoFloor(canvas, thirdFloorRect, "3F", buildUenoThirdFloorSpecs());
        drawPredictionFrames(canvas, imageBounds);
    }

    private void drawUenoFloor(Canvas canvas, RectF bounds, String label, List<IslandSpec> specs) {
        highlightPaint.setStyle(Paint.Style.FILL);
        highlightPaint.setColor(paper);
        canvas.drawRoundRect(bounds, dp(18), dp(18), highlightPaint);

        highlightPaint.setStyle(Paint.Style.STROKE);
        highlightPaint.setStrokeWidth(dp(3));
        highlightPaint.setColor(electricBlue);
        canvas.drawRoundRect(bounds, dp(18), dp(18), highlightPaint);

        textPaint.setTextAlign(Paint.Align.LEFT);
        textPaint.setColor(navy);
        textPaint.setFakeBoldText(true);
        textPaint.setTextSize(dp(14));
        canvas.drawText(label, bounds.left + dp(14), bounds.top + dp(20), textPaint);

        RectF inner = new RectF(
                bounds.left + dp(14),
                bounds.top + dp(28),
                bounds.right - dp(14),
                bounds.bottom - dp(14)
        );

        for (IslandSpec spec : specs) {
            drawUenoIsland(canvas, inner, spec);
        }
    }

    private void drawUenoIsland(Canvas canvas, RectF inner, IslandSpec spec) {
        List<JSONObject> seats = collectSeatsInRange(spec.startSeat, spec.endSeat);
        if (seats.isEmpty()) {
            return;
        }

        RectF islandRect = new RectF(
                inner.left + inner.width() * spec.left,
                inner.top + inner.height() * spec.top,
                inner.left + inner.width() * (spec.left + spec.width),
                inner.top + inner.height() * (spec.top + spec.height)
        );

        highlightPaint.setStyle(Paint.Style.FILL);
        highlightPaint.setColor(withAlpha(softBlue, 235));
        canvas.drawRoundRect(islandRect, dp(10), dp(10), highlightPaint);

        highlightPaint.setStyle(Paint.Style.STROKE);
        highlightPaint.setStrokeWidth(dp(1));
        highlightPaint.setColor(electricBlue);
        canvas.drawRoundRect(islandRect, dp(10), dp(10), highlightPaint);

        RectF stripeRect;
        if (spec.verticalLabel) {
            float stripeWidth = Math.max(dp(5), islandRect.width() * 0.16f);
            stripeRect = new RectF(
                    islandRect.centerX() - stripeWidth / 2f,
                    islandRect.top + dp(3),
                    islandRect.centerX() + stripeWidth / 2f,
                    islandRect.bottom - dp(3)
            );
        } else {
            float stripeHeight = Math.max(dp(5), islandRect.height() * 0.18f);
            stripeRect = new RectF(
                    islandRect.left + dp(3),
                    islandRect.centerY() - stripeHeight / 2f,
                    islandRect.right - dp(3),
                    islandRect.centerY() + stripeHeight / 2f
            );
        }
        highlightPaint.setStyle(Paint.Style.FILL);
        highlightPaint.setColor(withAlpha(electricBlue, 210));
        canvas.drawRoundRect(stripeRect, dp(6), dp(6), highlightPaint);

        drawIslandLabel(canvas, islandRect, spec, seats);
        layoutSeatsInIsland(spec, seats, islandRect);
    }

    private void drawIslandLabel(Canvas canvas, RectF islandRect, IslandSpec spec, List<JSONObject> seats) {
        String label = spec.overrideLabel != null && spec.overrideLabel.length() > 0
                ? spec.overrideLabel
                : dominantMachineLabel(seats);
        if (label.length() == 0) {
            return;
        }

        float textSize = Math.max(dp(7), Math.min(dp(13), Math.min(islandRect.width(), islandRect.height()) * 0.18f));
        textPaint.setColor(ink);
        textPaint.setFakeBoldText(true);
        textPaint.setTextAlign(Paint.Align.CENTER);
        textPaint.setTextSize(textSize);

        if (spec.verticalLabel) {
            canvas.save();
            canvas.rotate(-90f, islandRect.centerX(), islandRect.centerY());
            canvas.drawText(label, islandRect.centerX(), islandRect.centerY() + textSize * 0.28f, textPaint);
            canvas.restore();
        } else {
            canvas.drawText(label, islandRect.centerX(), islandRect.centerY() + textSize * 0.28f, textPaint);
        }
    }

    private void layoutSeatsInIsland(IslandSpec spec, List<JSONObject> seats, RectF islandRect) {
        int count = seats.size();
        int primaryCount = Math.max(1, spec.primaryCount);
        float padding = dp(4);
        float gap = dp(1);
        RectF seatBounds = new RectF(
                islandRect.left + padding,
                islandRect.top + padding,
                islandRect.right - padding,
                islandRect.bottom - padding
        );
        if (seatBounds.width() <= 0f || seatBounds.height() <= 0f) {
            return;
        }

        if (spec.verticalLabel) {
            int columns = primaryCount;
            int rows = (int) Math.ceil(count / (float) columns);
            float seatWidth = (seatBounds.width() - gap * Math.max(0, columns - 1)) / columns;
            float seatHeight = (seatBounds.height() - gap * Math.max(0, rows - 1)) / Math.max(1, rows);
            for (int index = 0; index < count; index++) {
                int column = index / Math.max(1, rows);
                int row = index % Math.max(1, rows);
                if (column >= columns) {
                    column = columns - 1;
                    row = Math.min(rows - 1, index - column * rows);
                }
                RectF seatRect = new RectF(
                        seatBounds.left + column * (seatWidth + gap),
                        seatBounds.top + row * (seatHeight + gap),
                        seatBounds.left + column * (seatWidth + gap) + seatWidth,
                        seatBounds.top + row * (seatHeight + gap) + seatHeight
                );
                rememberSeatArea(seats.get(index).optString("seat_no"), seatRect);
            }
        } else {
            int columns = primaryCount;
            int rows = (int) Math.ceil(count / (float) columns);
            float seatWidth = (seatBounds.width() - gap * Math.max(0, columns - 1)) / Math.max(1, columns);
            float seatHeight = (seatBounds.height() - gap * Math.max(0, rows - 1)) / Math.max(1, rows);
            for (int index = 0; index < count; index++) {
                int row = index / Math.max(1, columns);
                int column = index % Math.max(1, columns);
                RectF seatRect = new RectF(
                        seatBounds.left + column * (seatWidth + gap),
                        seatBounds.top + row * (seatHeight + gap),
                        seatBounds.left + column * (seatWidth + gap) + seatWidth,
                        seatBounds.top + row * (seatHeight + gap) + seatHeight
                );
                rememberSeatArea(seats.get(index).optString("seat_no"), seatRect);
            }
        }
    }

    private void rememberSeatArea(String seatNo, RectF rect) {
        if (seatNo.length() == 0 || imageBounds.width() <= 0f || imageBounds.height() <= 0f) {
            return;
        }
        coordinates.put(seatNo, new SeatArea(
                (rect.left - imageBounds.left) / imageBounds.width(),
                (rect.top - imageBounds.top) / imageBounds.height(),
                rect.width() / imageBounds.width(),
                rect.height() / imageBounds.height()
        ));
    }

    private List<IslandSpec> buildUenoSecondFloorSpecs() {
        List<IslandSpec> specs = new ArrayList<>();
        specs.add(new IslandSpec(2102, 2127, 0.03f, 0.10f, 0.09f, 0.30f, true, 2, ""));
        specs.add(new IslandSpec(2128, 2140, 0.15f, 0.10f, 0.08f, 0.28f, true, 1, ""));
        specs.add(new IslandSpec(2141, 2153, 0.28f, 0.08f, 0.07f, 0.32f, true, 1, ""));
        specs.add(new IslandSpec(2154, 2166, 0.38f, 0.09f, 0.07f, 0.30f, true, 1, ""));
        specs.add(new IslandSpec(2167, 2179, 0.49f, 0.11f, 0.06f, 0.25f, true, 1, ""));
        specs.add(new IslandSpec(2180, 2192, 0.57f, 0.07f, 0.07f, 0.32f, true, 1, ""));
        specs.add(new IslandSpec(2193, 2206, 0.66f, 0.09f, 0.06f, 0.30f, true, 1, ""));
        specs.add(new IslandSpec(2207, 2242, 0.75f, 0.09f, 0.10f, 0.33f, true, 2, ""));
        specs.add(new IslandSpec(2243, 2259, 0.88f, 0.10f, 0.05f, 0.30f, true, 1, ""));
        specs.add(new IslandSpec(2001, 2007, 0.03f, 0.54f, 0.06f, 0.19f, true, 1, ""));
        specs.add(new IslandSpec(2008, 2013, 0.14f, 0.53f, 0.06f, 0.16f, true, 1, ""));
        specs.add(new IslandSpec(2014, 2031, 0.21f, 0.52f, 0.09f, 0.19f, true, 2, ""));
        specs.add(new IslandSpec(2032, 2049, 0.36f, 0.48f, 0.11f, 0.23f, true, 2, ""));
        specs.add(new IslandSpec(2050, 2069, 0.54f, 0.47f, 0.11f, 0.24f, true, 2, ""));
        specs.add(new IslandSpec(2070, 2082, 0.70f, 0.53f, 0.07f, 0.15f, true, 2, ""));
        specs.add(new IslandSpec(2260, 2282, 0.80f, 0.47f, 0.12f, 0.24f, true, 3, ""));
        specs.add(new IslandSpec(2083, 2091, 0.25f, 0.80f, 0.11f, 0.05f, false, 4, ""));
        specs.add(new IslandSpec(2092, 2101, 0.38f, 0.80f, 0.20f, 0.05f, false, 5, ""));
        return specs;
    }

    private List<IslandSpec> buildUenoThirdFloorSpecs() {
        List<IslandSpec> specs = new ArrayList<>();
        specs.add(new IslandSpec(3030, 3047, 0.07f, 0.10f, 0.08f, 0.40f, true, 1, ""));
        specs.add(new IslandSpec(3048, 3062, 0.39f, 0.10f, 0.09f, 0.22f, true, 2, ""));
        specs.add(new IslandSpec(3088, 3101, 0.63f, 0.10f, 0.09f, 0.22f, true, 2, ""));
        specs.add(new IslandSpec(3102, 3114, 0.75f, 0.10f, 0.06f, 0.20f, true, 1, ""));
        specs.add(new IslandSpec(3136, 3148, 0.89f, 0.06f, 0.05f, 0.20f, true, 1, ""));
        specs.add(new IslandSpec(3149, 3160, 0.89f, 0.30f, 0.05f, 0.18f, true, 1, ""));
        specs.add(new IslandSpec(3021, 3029, 0.41f, 0.71f, 0.08f, 0.10f, true, 2, ""));
        specs.add(new IslandSpec(3063, 3087, 0.79f, 0.70f, 0.12f, 0.13f, true, 4, ""));
        specs.add(new IslandSpec(3005, 3012, 0.63f, 0.84f, 0.18f, 0.05f, false, 4, ""));
        return specs;
    }

    private List<JSONObject> collectSeatsInRange(int startSeat, int endSeat) {
        List<JSONObject> matched = new ArrayList<>();
        JSONArray rows = floorMap == null ? null : floorMap.optJSONArray("rows");
        if (rows == null) {
            return matched;
        }
        for (int rowIndex = 0; rowIndex < rows.length(); rowIndex++) {
            JSONObject row = rows.optJSONObject(rowIndex);
            JSONArray rowSeats = row == null ? null : row.optJSONArray("seats");
            if (rowSeats == null) {
                continue;
            }
            for (int seatIndex = 0; seatIndex < rowSeats.length(); seatIndex++) {
                JSONObject seat = rowSeats.optJSONObject(seatIndex);
                if (seat == null) {
                    continue;
                }
                int seatNo = seatNumber(seat.optString("seat_no"));
                if (seatNo >= startSeat && seatNo <= endSeat) {
                    matched.add(seat);
                }
            }
        }
        Collections.sort(matched, new Comparator<JSONObject>() {
            @Override
            public int compare(JSONObject left, JSONObject right) {
                return Integer.compare(seatNumber(left.optString("seat_no")), seatNumber(right.optString("seat_no")));
            }
        });
        return matched;
    }

    private String dominantMachineLabel(List<JSONObject> seats) {
        if (seats.isEmpty()) {
            return "";
        }
        String label = seats.get(0).optString("machine_name");
        return compressMachineName(label);
    }

    private String compressMachineName(String machineName) {
        String label = machineName == null ? "" : machineName.trim();
        label = label.replace("スマスロ", "");
        label = label.replace("A‐SLOT+ ", "");
        label = label.replace("A-SLOT+ ", "");
        label = label.replace("L ", "");
        label = label.replace(" THE ANIMATION", "");
        label = label.replace(" ～", " ");
        if (label.length() > 14) {
            label = label.substring(0, 14);
        }
        return label;
    }

    private void drawFloorSection(
            Canvas canvas,
            RectF bounds,
            String floorLabel,
            String floorPrefix,
            int seatsPerColumn,
            int aisleEvery
    ) {
        highlightPaint.setStyle(Paint.Style.FILL);
        highlightPaint.setColor(sectionPaper);
        canvas.drawRoundRect(bounds, dp(18), dp(18), highlightPaint);

        highlightPaint.setStyle(Paint.Style.STROKE);
        highlightPaint.setStrokeWidth(dp(1));
        highlightPaint.setColor(line);
        canvas.drawRoundRect(bounds, dp(18), dp(18), highlightPaint);

        List<FloorColumn> columns = buildFloorColumns(floorPrefix, seatsPerColumn);

        textPaint.setTextAlign(Paint.Align.LEFT);
        textPaint.setColor(navy);
        textPaint.setFakeBoldText(true);
        textPaint.setTextSize(dp(13));
        canvas.drawText(floorLabel, bounds.left + dp(12), bounds.top + dp(18), textPaint);

        int totalSeats = 0;
        for (FloorColumn column : columns) {
            totalSeats += column.seatCount;
        }
        textPaint.setFakeBoldText(false);
        textPaint.setColor(muted);
        textPaint.setTextSize(dp(9));
        canvas.drawText(totalSeats + " seats", bounds.left + dp(12), bounds.top + dp(31), textPaint);

        RectF inner = new RectF(
                bounds.left + dp(10),
                bounds.top + dp(40),
                bounds.right - dp(10),
                bounds.bottom - dp(10)
        );
        if (columns.isEmpty() || inner.width() <= 0f || inner.height() <= 0f) {
            drawSectionNote(canvas, inner, "No seat layout");
            return;
        }

        float narrowGap = dp(4);
        float wideGap = dp(12);
        float totalGap = 0f;
        for (int i = 0; i < columns.size() - 1; i++) {
            totalGap += columnGapFor(i, aisleEvery, narrowGap, wideGap);
        }

        float availableWidth = Math.max(dp(24), inner.width() - totalGap);
        float columnWidth = availableWidth / Math.max(1, columns.size());
        float seatGap = dp(2);
        float blockGap = dp(8);
        float seatHeight = computeSeatHeight(columns, inner.height(), seatGap, blockGap);
        seatHeight = Math.max(dp(10), Math.min(dp(18), seatHeight));

        float x = inner.left;
        for (int columnIndex = 0; columnIndex < columns.size(); columnIndex++) {
            FloorColumn column = columns.get(columnIndex);
            float columnHeight = measureColumnHeight(column, seatHeight, seatGap, blockGap);
            float y = inner.top + Math.max(0f, (inner.height() - columnHeight) / 2f);

            for (int blockIndex = 0; blockIndex < column.blocks.size(); blockIndex++) {
                SeatBlock block = column.blocks.get(blockIndex);
                float blockTop = y;
                for (int seatIndex = 0; seatIndex < block.seats.size(); seatIndex++) {
                    JSONObject seat = block.seats.get(seatIndex);
                    RectF seatRect = new RectF(x, y, x + columnWidth, y + seatHeight);
                    drawSchematicSeat(canvas, seatRect, seat);
                    y += seatHeight;
                    if (seatIndex < block.seats.size() - 1) {
                        y += seatGap;
                    }
                }
                float blockBottom = y;
                drawBlockOutline(canvas, new RectF(
                        x - dp(1),
                        blockTop - dp(1),
                        x + columnWidth + dp(1),
                        blockBottom + dp(1)
                ));
                if (blockIndex < column.blocks.size() - 1) {
                    y += blockGap;
                }
            }

            float gapAfter = columnGapFor(columnIndex, aisleEvery, narrowGap, wideGap);
            if (columnIndex < columns.size() - 1 && gapAfter > narrowGap + 0.5f) {
                drawAisleAccent(canvas, new RectF(
                        x + columnWidth + dp(1),
                        inner.top + dp(6),
                        x + columnWidth + gapAfter - dp(1),
                        inner.bottom - dp(6)
                ));
            }
            x += columnWidth + gapAfter;
        }
    }

    private void drawSectionNote(Canvas canvas, RectF bounds, String message) {
        textPaint.setTextAlign(Paint.Align.CENTER);
        textPaint.setFakeBoldText(false);
        textPaint.setColor(muted);
        textPaint.setTextSize(dp(11));
        canvas.drawText(message, bounds.centerX(), bounds.centerY(), textPaint);
    }

    private void drawAisleAccent(Canvas canvas, RectF rect) {
        highlightPaint.setStyle(Paint.Style.FILL);
        highlightPaint.setColor(aisleTint);
        canvas.drawRoundRect(rect, dp(8), dp(8), highlightPaint);
    }

    private void drawBlockOutline(Canvas canvas, RectF rect) {
        highlightPaint.setStyle(Paint.Style.STROKE);
        highlightPaint.setStrokeWidth(dp(1));
        highlightPaint.setColor(withAlpha(line, 210));
        canvas.drawRoundRect(rect, dp(6), dp(6), highlightPaint);
    }

    private void drawSchematicSeat(Canvas canvas, RectF rect, JSONObject seat) {
        int rank = seat.optInt("rank", 0);
        int fillColor = rank > 0 ? withAlpha(rankColor(rank), rank <= 3 ? 76 : 44) : softBlue;
        int strokeColor = rank > 0 ? rankColor(rank) : line;

        highlightPaint.setStyle(Paint.Style.FILL);
        highlightPaint.setColor(fillColor);
        canvas.drawRoundRect(rect, dp(4), dp(4), highlightPaint);

        highlightPaint.setStyle(Paint.Style.STROKE);
        highlightPaint.setStrokeWidth(rank > 0 && rank <= 3 ? dp(2) : dp(1));
        highlightPaint.setColor(strokeColor);
        canvas.drawRoundRect(rect, dp(4), dp(4), highlightPaint);

        String seatNo = seat.optString("seat_no");
        float textSize = Math.max(
                dp(6),
                Math.min(dp(10), Math.min(rect.height() * 0.52f, rect.width() * 0.34f))
        );
        textPaint.setTextAlign(Paint.Align.CENTER);
        textPaint.setColor(rank > 0 ? ink : muted);
        textPaint.setFakeBoldText(rank > 0);
        textPaint.setTextSize(textSize);
        canvas.drawText(seatNo, rect.centerX(), rect.centerY() + textSize * 0.32f, textPaint);

        if (imageBounds.width() > 0f && imageBounds.height() > 0f && seatNo.length() > 0) {
            coordinates.put(seatNo, new SeatArea(
                    (rect.left - imageBounds.left) / imageBounds.width(),
                    (rect.top - imageBounds.top) / imageBounds.height(),
                    rect.width() / imageBounds.width(),
                    rect.height() / imageBounds.height()
            ));
        }
    }

    private List<FloorColumn> buildFloorColumns(String floorPrefix, int seatsPerColumn) {
        List<SeatBlock> blocks = buildSeatBlocks(floorPrefix);
        List<FloorColumn> columns = new ArrayList<>();
        if (blocks.isEmpty()) {
            return columns;
        }

        FloorColumn current = new FloorColumn();
        for (SeatBlock block : blocks) {
            if (!current.blocks.isEmpty() && current.seatCount + block.seats.size() > seatsPerColumn) {
                columns.add(current);
                current = new FloorColumn();
            }
            current.add(block);
        }
        if (!current.blocks.isEmpty()) {
            columns.add(current);
        }

        if (columns.size() > 1) {
            FloorColumn last = columns.get(columns.size() - 1);
            FloorColumn previous = columns.get(columns.size() - 2);
            if (last.seatCount < Math.max(8, seatsPerColumn / 2)) {
                for (SeatBlock block : last.blocks) {
                    previous.add(block);
                }
                columns.remove(columns.size() - 1);
            }
        }
        return columns;
    }

    private List<SeatBlock> buildSeatBlocks(String floorPrefix) {
        List<JSONObject> seats = collectFloorSeats(floorPrefix);
        List<SeatBlock> blocks = new ArrayList<>();
        if (seats.isEmpty()) {
            return blocks;
        }

        SeatBlock current = null;
        JSONObject previous = null;
        for (JSONObject seat : seats) {
            if (current == null
                    || !sameMachine(previous, seat)
                    || !isConsecutiveSeat(previous, seat)) {
                current = new SeatBlock(seat.optString("machine_name"));
                blocks.add(current);
            }
            current.seats.add(seat);
            previous = seat;
        }
        return blocks;
    }

    private List<JSONObject> collectFloorSeats(String floorPrefix) {
        List<JSONObject> seats = new ArrayList<>();
        JSONArray rows = floorMap == null ? null : floorMap.optJSONArray("rows");
        if (rows == null) {
            return seats;
        }
        for (int rowIndex = 0; rowIndex < rows.length(); rowIndex++) {
            JSONObject row = rows.optJSONObject(rowIndex);
            JSONArray rowSeats = row == null ? null : row.optJSONArray("seats");
            if (rowSeats == null) {
                continue;
            }
            for (int seatIndex = 0; seatIndex < rowSeats.length(); seatIndex++) {
                JSONObject seat = rowSeats.optJSONObject(seatIndex);
                if (seat == null) {
                    continue;
                }
                String seatNo = seat.optString("seat_no");
                if (seatNo.startsWith(floorPrefix)) {
                    seats.add(seat);
                }
            }
        }
        Collections.sort(seats, new Comparator<JSONObject>() {
            @Override
            public int compare(JSONObject left, JSONObject right) {
                return Integer.compare(seatNumber(left.optString("seat_no")), seatNumber(right.optString("seat_no")));
            }
        });
        return seats;
    }

    private boolean sameMachine(JSONObject left, JSONObject right) {
        if (left == null || right == null) {
            return false;
        }
        return left.optString("machine_name").equals(right.optString("machine_name"));
    }

    private boolean isConsecutiveSeat(JSONObject left, JSONObject right) {
        if (left == null || right == null) {
            return false;
        }
        return seatNumber(right.optString("seat_no")) - seatNumber(left.optString("seat_no")) == 1;
    }

    private int seatNumber(String seatNo) {
        StringBuilder digits = new StringBuilder();
        for (int i = 0; i < seatNo.length(); i++) {
            char character = seatNo.charAt(i);
            if (Character.isDigit(character)) {
                digits.append(character);
            }
        }
        if (digits.length() == 0) {
            return 0;
        }
        return Integer.parseInt(digits.toString());
    }

    private float computeSeatHeight(List<FloorColumn> columns, float availableHeight, float seatGap, float blockGap) {
        float best = availableHeight;
        for (FloorColumn column : columns) {
            if (column.seatCount == 0) {
                continue;
            }
            int seatGapCount = Math.max(0, column.seatCount - column.blocks.size());
            int blockGapCount = Math.max(0, column.blocks.size() - 1);
            float extra = seatGapCount * seatGap + blockGapCount * blockGap;
            float candidate = (availableHeight - extra) / column.seatCount;
            if (candidate < best) {
                best = candidate;
            }
        }
        return best <= 0f ? dp(10) : best;
    }

    private float measureColumnHeight(FloorColumn column, float seatHeight, float seatGap, float blockGap) {
        if (column.seatCount == 0) {
            return 0f;
        }
        int seatGapCount = Math.max(0, column.seatCount - column.blocks.size());
        int blockGapCount = Math.max(0, column.blocks.size() - 1);
        return (column.seatCount * seatHeight) + (seatGapCount * seatGap) + (blockGapCount * blockGap);
    }

    private float columnGapFor(int index, int aisleEvery, float narrowGap, float wideGap) {
        if (index < 0) {
            return 0f;
        }
        return ((index + 1) % aisleEvery == 0) ? wideGap : narrowGap;
    }

    private RectF drawFloorImages(Canvas canvas) {
        float padding = dp(10);
        float gap = floorBitmaps.size() > 1 ? dp(8) : 0;
        float maxWidth = Math.max(1f, getWidth() - padding * 2);
        float totalAspectHeight = 0f;
        for (Bitmap bitmap : floorBitmaps) {
            totalAspectHeight += (float) bitmap.getHeight() / Math.max(1, bitmap.getWidth());
        }
        float drawWidth = maxWidth;
        if (zoomEnabled && totalAspectHeight > 0f) {
            float maxHeight = Math.max(1f, getHeight() - padding * 2 - gap * Math.max(0, floorBitmaps.size() - 1));
            drawWidth = Math.max(1f, Math.min(maxWidth, maxHeight / totalAspectHeight));
        }
        float left = (getWidth() - drawWidth) / 2f;
        float y = padding;
        imageBounds.set(left, y, left + drawWidth, y);
        for (Bitmap bitmap : floorBitmaps) {
            float height = drawWidth * ((float) bitmap.getHeight() / Math.max(1, bitmap.getWidth()));
            RectF imageRect = new RectF(left, y, left + drawWidth, y + height);
            canvas.drawBitmap(bitmap, null, imageRect, imagePaint);
            imageBounds.union(imageRect);
            y += height + gap;
        }
        return new RectF(imageBounds);
    }

    private void drawPredictionFrames(Canvas canvas, RectF imageRect) {
        if (coordinates.isEmpty() || storePayload == null) {
            return;
        }
        JSONArray predictions = storePayload.optJSONArray("predictions");
        if (predictions == null) {
            return;
        }
        for (int i = predictions.length() - 1; i >= 0; i--) {
            JSONObject prediction = predictions.optJSONObject(i);
            if (prediction == null) {
                continue;
            }
            int rank = prediction.optInt("rank", i + 1);
            SeatArea area = coordinates.get(prediction.optString("seat_no"));
            if (area == null) {
                continue;
            }
            RectF seatRect = new RectF(
                    imageRect.left + imageRect.width() * area.x,
                    imageRect.top + imageRect.height() * area.y,
                    imageRect.left + imageRect.width() * (area.x + area.width),
                    imageRect.top + imageRect.height() * (area.y + area.height)
            );
            drawPredictionFrame(canvas, seatRect, rank);
        }
    }

    private void drawPredictionFrame(Canvas canvas, RectF seatRect, int rank) {
        int color = rankColor(rank);
        highlightPaint.setStyle(Paint.Style.FILL);
        highlightPaint.setColor(withAlpha(color, rank <= 3 ? 72 : 42));
        canvas.drawRoundRect(seatRect, dp(3), dp(3), highlightPaint);

        highlightPaint.setStyle(Paint.Style.STROKE);
        highlightPaint.setStrokeWidth(rank <= 3 ? dp(3) : dp(2));
        highlightPaint.setColor(color);
        canvas.drawRoundRect(seatRect, dp(3), dp(3), highlightPaint);
    }

    private void drawCoordinateNotice(Canvas canvas, RectF imageRect) {
        textPaint.setColor(muted);
        textPaint.setFakeBoldText(false);
        textPaint.setTextAlign(Paint.Align.CENTER);
        textPaint.setTextSize(dp(12));
        canvas.drawText(
                "Seat coordinate data is not ready yet.",
                getWidth() / 2f,
                Math.min(getHeight() - dp(18), imageRect.bottom + dp(22)),
                textPaint
        );
    }

    private void drawGridOnly(Canvas canvas) {
        JSONArray rows = floorMap.optJSONArray("rows");
        if (rows == null || rows.length() == 0) {
            drawEmpty(canvas, "No seat data.");
            return;
        }
        float left = dp(10);
        float top = dp(10);
        float width = getWidth() - dp(20);
        int maxRows = Math.max(1, Math.min(rows.length(), (int) ((getHeight() - dp(20)) / dp(28))));
        for (int rowIndex = 0; rowIndex < maxRows; rowIndex++) {
            JSONObject row = rows.optJSONObject(rowIndex);
            JSONArray seats = row == null ? null : row.optJSONArray("seats");
            if (seats == null || seats.length() == 0) {
                continue;
            }
            int count = seats.length();
            float gap = dp(3);
            float seatWidth = Math.max(dp(28), (width - gap * (count - 1)) / count);
            float seatHeight = dp(24);
            float y = top + rowIndex * dp(28);
            for (int i = 0; i < count; i++) {
                JSONObject seat = seats.optJSONObject(i);
                if (seat == null) {
                    continue;
                }
                float x = left + i * (seatWidth + gap);
                drawGridSeat(canvas, x, y, seatWidth, seatHeight, seat);
            }
        }
    }

    private void drawGridSeat(Canvas canvas, float x, float y, float width, float height, JSONObject seat) {
        highlightPaint.setStyle(Paint.Style.FILL);
        highlightPaint.setColor(seat.optInt("rank", 0) > 0 ? rankColor(seat.optInt("rank")) : normal);
        RectF rect = new RectF(x, y, x + width, y + height);
        canvas.drawRoundRect(rect, dp(8), dp(8), highlightPaint);

        highlightPaint.setStyle(Paint.Style.STROKE);
        highlightPaint.setStrokeWidth(dp(1));
        highlightPaint.setColor(line);
        canvas.drawRoundRect(rect, dp(8), dp(8), highlightPaint);

        textPaint.setTextAlign(Paint.Align.CENTER);
        textPaint.setColor(seat.optInt("rank", 0) > 0 ? 0xFFFFFFFF : muted);
        textPaint.setFakeBoldText(seat.optInt("rank", 0) > 0);
        textPaint.setTextSize(dp(9));
        canvas.drawText(seat.optString("seat_no"), rect.centerX(), rect.centerY() + dp(3), textPaint);
    }

    private void drawEmpty(Canvas canvas, String message) {
        textPaint.setColor(muted);
        textPaint.setFakeBoldText(false);
        textPaint.setTextAlign(Paint.Align.CENTER);
        textPaint.setTextSize(dp(14));
        canvas.drawText(message, getWidth() / 2f, getHeight() / 2f, textPaint);
    }

    private void loadFloorAssets() {
        if (floorMap == null) {
            return;
        }
        JSONArray imageAssets = floorMap.optJSONArray("image_assets");
        if (imageAssets != null && imageAssets.length() > 0) {
            for (int i = 0; i < imageAssets.length(); i++) {
                loadFloorBitmap(imageAssets.optString(i));
            }
        } else {
            loadFloorBitmap(floorMap.optString("image_asset"));
        }

        String coordinateAsset = floorMap.optString("coordinates_asset");
        if (coordinateAsset.length() > 0) {
            try {
                JSONObject payload = new JSONObject(readAsset(coordinateAsset));
                JSONArray seats = payload.optJSONArray("seats");
                if (seats != null) {
                    for (int i = 0; i < seats.length(); i++) {
                        JSONObject seat = seats.optJSONObject(i);
                        if (seat == null) {
                            continue;
                        }
                        String seatNo = seat.optString("seat_no");
                        if (seatNo.length() == 0) {
                            continue;
                        }
                        coordinates.put(seatNo, new SeatArea(
                                (float) seat.optDouble("x", 0.0),
                                (float) seat.optDouble("y", 0.0),
                                (float) seat.optDouble("w", 0.018),
                                (float) seat.optDouble("h", 0.024)
                        ));
                    }
                }
            } catch (Exception ignored) {
                coordinates.clear();
            }
        }
    }

    private void loadFloorBitmap(String imageAsset) {
        if (imageAsset == null || imageAsset.length() == 0) {
            return;
        }
        try {
            InputStream stream = getContext().getAssets().open(imageAsset);
            Bitmap bitmap = BitmapFactory.decodeStream(stream);
            stream.close();
            if (bitmap != null) {
                floorBitmaps.add(bitmap);
            }
        } catch (IOException ignored) {
            // Missing optional floor image assets fall back to the generated seat grid.
        }
    }

    private String readAsset(String path) throws IOException {
        InputStream stream = getContext().getAssets().open(path);
        BufferedReader reader = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8));
        StringBuilder builder = new StringBuilder();
        String line;
        while ((line = reader.readLine()) != null) {
            builder.append(line).append('\n');
        }
        reader.close();
        return builder.toString();
    }

    private int rankColor(int rank) {
        if (rank == 1) {
            return gold;
        }
        if (rank == 2) {
            return silver;
        }
        if (rank == 3) {
            return bronze;
        }
        return red;
    }

    private int withAlpha(int color, int alpha) {
        return (color & 0x00FFFFFF) | ((alpha & 0xFF) << 24);
    }

    private boolean handleSeatTap(float screenX, float screenY) {
        JSONObject prediction = findPredictionAt(screenX, screenY);
        if (prediction == null || seatTapListener == null) {
            return false;
        }
        seatTapListener.onSeatTap(prediction);
        return true;
    }

    private JSONObject findPredictionAt(float screenX, float screenY) {
        if (storePayload == null || coordinates.isEmpty() || imageBounds.width() <= 0f || imageBounds.height() <= 0f) {
            return null;
        }
        JSONArray predictions = storePayload.optJSONArray("predictions");
        if (predictions == null) {
            return null;
        }

        float[] point = unprojectTouch(screenX, screenY);
        float slop = dp(10) / (zoomEnabled ? Math.max(1f, zoomScale) : 1f);
        for (int i = 0; i < predictions.length(); i++) {
            JSONObject prediction = predictions.optJSONObject(i);
            if (prediction == null) {
                continue;
            }
            SeatArea area = coordinates.get(prediction.optString("seat_no"));
            if (area == null) {
                continue;
            }
            RectF seatRect = new RectF(
                    imageBounds.left + imageBounds.width() * area.x,
                    imageBounds.top + imageBounds.height() * area.y,
                    imageBounds.left + imageBounds.width() * (area.x + area.width),
                    imageBounds.top + imageBounds.height() * (area.y + area.height)
            );
            seatRect.inset(-slop, -slop);
            if (seatRect.contains(point[0], point[1])) {
                return prediction;
            }
        }
        return null;
    }

    private float[] unprojectTouch(float screenX, float screenY) {
        return unprojectTouch(screenX, screenY, zoomScale, panX, panY);
    }

    private float[] unprojectTouch(float screenX, float screenY, float scale, float panOffsetX, float panOffsetY) {
        if (!zoomEnabled) {
            return new float[]{screenX, screenY};
        }
        float centerX = getWidth() / 2f;
        float centerY = getHeight() / 2f;
        float safeScale = Math.max(1f, scale);
        float x = centerX + ((screenX - panOffsetX) - centerX) / safeScale;
        float y = centerY + ((screenY - panOffsetY) - centerY) / safeScale;
        return new float[]{x, y};
    }

    private float projectX(float contentX, float scale) {
        float centerX = getWidth() / 2f;
        return centerX + (contentX - centerX) * scale;
    }

    private float projectY(float contentY, float scale) {
        float centerY = getHeight() / 2f;
        return centerY + (contentY - centerY) * scale;
    }

    private void clampPan() {
        if (!zoomEnabled || imageBounds.width() <= 0f || imageBounds.height() <= 0f) {
            panX = 0f;
            panY = 0f;
            return;
        }
        if (zoomScale <= 1.01f) {
            resetZoom();
            return;
        }

        float margin = dp(10);
        float viewWidth = getWidth();
        float viewHeight = getHeight();

        float scaledLeft = projectX(imageBounds.left, zoomScale);
        float scaledRight = projectX(imageBounds.right, zoomScale);
        float scaledTop = projectY(imageBounds.top, zoomScale);
        float scaledBottom = projectY(imageBounds.bottom, zoomScale);

        float scaledWidth = scaledRight - scaledLeft;
        float scaledHeight = scaledBottom - scaledTop;

        if (scaledWidth <= viewWidth - margin * 2f) {
            float scaledCenterX = (scaledLeft + scaledRight) / 2f;
            panX = viewWidth / 2f - scaledCenterX;
        } else {
            float minPanX = viewWidth - margin - scaledRight;
            float maxPanX = margin - scaledLeft;
            panX = Math.max(minPanX, Math.min(maxPanX, panX));
        }

        if (scaledHeight <= viewHeight - margin * 2f) {
            float scaledCenterY = (scaledTop + scaledBottom) / 2f;
            panY = viewHeight / 2f - scaledCenterY;
        } else {
            float minPanY = viewHeight - margin - scaledBottom;
            float maxPanY = margin - scaledTop;
            panY = Math.max(minPanY, Math.min(maxPanY, panY));
        }
    }

    private void resetZoom() {
        zoomScale = 1f;
        panX = 0f;
        panY = 0f;
    }

    private int dp(int value) {
        return (int) (value * getResources().getDisplayMetrics().density + 0.5f);
    }

    private static final class SeatBlock {
        final String machineName;
        final List<JSONObject> seats = new ArrayList<>();

        SeatBlock(String machineName) {
            this.machineName = machineName;
        }
    }

    private static final class FloorColumn {
        final List<SeatBlock> blocks = new ArrayList<>();
        int seatCount = 0;

        void add(SeatBlock block) {
            blocks.add(block);
            seatCount += block.seats.size();
        }
    }

    private static final class IslandSpec {
        final int startSeat;
        final int endSeat;
        final float left;
        final float top;
        final float width;
        final float height;
        final boolean verticalLabel;
        final int primaryCount;
        final String overrideLabel;

        IslandSpec(
                int startSeat,
                int endSeat,
                float left,
                float top,
                float width,
                float height,
                boolean verticalLabel,
                int primaryCount,
                String overrideLabel
        ) {
            this.startSeat = startSeat;
            this.endSeat = endSeat;
            this.left = left;
            this.top = top;
            this.width = width;
            this.height = height;
            this.verticalLabel = verticalLabel;
            this.primaryCount = primaryCount;
            this.overrideLabel = overrideLabel;
        }
    }

    private static final class SeatArea {
        final float x;
        final float y;
        final float width;
        final float height;

        SeatArea(float x, float y, float width, float height) {
            this.x = x;
            this.y = y;
            this.width = width;
            this.height = height;
        }
    }

    public interface OnSeatTapListener {
        void onSeatTap(JSONObject prediction);
    }
}
