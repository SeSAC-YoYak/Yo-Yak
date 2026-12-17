package com.yoyak.health;

import com.yoyak.device.DeviceUser;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import java.time.OffsetDateTime;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

// 사용자 알레르기: 약은 DUR 성분·ATC 계열로, 식품은 분류 코드로 매칭 (data/mapping/tables/allergy_chips.csv)
@Entity
@Table(
    name = "user_allergy",
    indexes = {
        @Index(name = "ix_user_allergy_device_user_id", columnList = "device_user_id"),
        @Index(name = "ix_user_allergy_ingredient_code", columnList = "ingredient_code"),
        @Index(name = "ix_user_allergy_allergen_group_code", columnList = "allergen_group_code")
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class UserAllergy {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @Enumerated(EnumType.STRING)
    @Column(name = "allergy_type", nullable = false, length = 10)
    private AllergyType allergyType;

    // 고른 칩 이름. 식품은 요청에 칩 이름이 없어 분류명 (예: 굴)
    @Column(name = "input_name", nullable = false, length = 100)
    private String inputName;

    // DUR 성분 코드 (예: D000452)
    @Column(name = "ingredient_code", length = 20)
    private String ingredientCode;

    // ATC 계열 앞자리. 항생제·조영제 칩만 (예: J01C)
    @Column(name = "atc_code", length = 10)
    private String atcCode;

    @Column(name = "allergen_group_code", length = 30)
    private String allergenGroupCode;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    public static UserAllergy drug(DeviceUser deviceUser, String inputName, String ingredientCode, String atcCode) {
        UserAllergy userAllergy = new UserAllergy();
        userAllergy.deviceUser = deviceUser;
        userAllergy.allergyType = AllergyType.DRUG;
        userAllergy.inputName = inputName;
        userAllergy.ingredientCode = ingredientCode;
        userAllergy.atcCode = atcCode;
        return userAllergy;
    }

    // schema.sql CHECK: FOOD는 allergen_group_code가 꼭 있어야 한다
    public static UserAllergy food(DeviceUser deviceUser, AllergenGroup allergenGroup) {
        UserAllergy userAllergy = new UserAllergy();
        userAllergy.deviceUser = deviceUser;
        userAllergy.allergyType = AllergyType.FOOD;
        userAllergy.inputName = allergenGroup.getName();
        userAllergy.allergenGroupCode = allergenGroup.getCode();
        return userAllergy;
    }
}
